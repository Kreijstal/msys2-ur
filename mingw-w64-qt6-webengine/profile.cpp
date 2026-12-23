// Public API checks with real pages, a loopback origin and disposable profiles.
#include <QApplication>
#include <QFile>
#include <QProcess>
#include <QSignalSpy>
#include <QTcpServer>
#include <QTcpSocket>
#include <QTemporaryDir>
#include <QTest>
#include <QWebChannel>
#include <QWebEngineCookieStore>
#include <QWebEngineFindTextResult>
#include <QWebEnginePage>
#include <QWebEnginePermission>
#include <QWebEngineProfileBuilder>
#include <QWebEngineView>
#include <QtWebEngineCore/qtwebenginecoreglobal.h>

#include <atomic>
#include <memory>

class InspectorPage : public QWebEnginePage
{
public:
    using QWebEnginePage::QWebEnginePage;
    QString destination;
    QString suggestion;
    int saves = 0;

    QStringList chooseFiles(FileSelectionMode mode, const QStringList &oldFiles,
                            const QStringList &) override
    {
        if (mode != FileSelectSave)
            return {};
        ++saves;
        suggestion = oldFiles.value(0);
        return destination.isEmpty() ? QStringList() : QStringList{destination};
    }
};

class ProfileTest : public QObject
{
    Q_OBJECT
    QTemporaryDir directory;
    QTcpServer server;
    QUrl origin;
    QHash<QByteArray, QByteArray> cookies;

    void respond(QTcpSocket *socket)
    {
        const auto headers = socket->peek(socket->bytesAvailable());
        if (!headers.contains("\r\n\r\n"))
            return;
        const auto path = headers.split(' ').value(1);
        if (path == "/worker.js") {
            socket->write("HTTP/1.1 200 OK\r\nContent-Type: application/javascript\r\n"
                          "Connection: close\r\nCache-Control: no-store\r\n\r\n"
                          "self.addEventListener('install', () => self.skipWaiting());");
            socket->disconnectFromHost();
            return;
        }
        cookies[path].clear();
        for (const auto &line : headers.split('\n')) {
            if (line.toLower().startsWith("cookie:"))
                cookies[path] = line.mid(7).trimmed();
        }
        QByteArray response = "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n"
                              "Connection: close\r\nCache-Control: no-store\r\n";
        if (path == "/allow")
            response += "Set-Cookie: token=first; Path=/; SameSite=Lax\r\n";
        if (path == "/deny")
            response += "Set-Cookie: token=blocked; Path=/; SameSite=Lax\r\n";
        socket->write(response + "\r\n<!doctype html><title>test</title>"
                                 "<p>apricot and apricot</p>");
        socket->disconnectFromHost();
    }

    bool load(QWebEnginePage &page, const QString &path)
    {
        QSignalSpy loaded(&page, &QWebEnginePage::loadFinished);
        page.load(origin.resolved(QUrl(path)));
        return (loaded.size() || loaded.wait(30000)) && loaded.last().first().toBool()
                && page.renderProcessPid() > 0;
    }

private slots:
    void initTestCase()
    {
        qInfo() << "Qt WebEngine Chromium" << qWebEngineChromiumVersion();
        if (!qEnvironmentVariableIsSet("QT_PROBE_CONTROL"))
            QCOMPARE(QByteArray(qWebEngineChromiumVersion()), QByteArray("160.0.8195.45"));
        QVERIFY(directory.isValid());
        connect(&server, &QTcpServer::newConnection, this, [this] {
            while (auto *client = server.nextPendingConnection()) {
                connect(client, &QTcpSocket::disconnected, client, &QObject::deleteLater);
                connect(client, &QTcpSocket::readyRead, client, [this, client] { respond(client); });
            }
        });
        QVERIFY(server.listen(QHostAddress::LocalHost));
        origin = QUrl(QString("http://127.0.0.1:%1/").arg(server.serverPort()));
    }

    void cookieFilter()
    {
        // The network callback can run off the UI thread.
        auto denied = std::make_shared<std::atomic<int>>(0);
        QWebEngineProfile profile;
        QVERIFY(profile.isOffTheRecord());
        QWebEnginePage page(&profile);
        QVERIFY(load(page, "/allow"));
        QVERIFY(load(page, "/read"));
        QCOMPARE(cookies.value("/read"), QByteArray("token=first"));
        profile.cookieStore()->setCookieFilter([denied](const auto &) {
            ++*denied;
            return false;
        });
        QVERIFY(load(page, "/deny"));
        QVERIFY(denied->load() > 0);
        QVERIFY(cookies.contains("/deny") && cookies.value("/deny").isEmpty());
        profile.cookieStore()->setCookieFilter({});
        QVERIFY(load(page, "/restored"));
        QCOMPARE(cookies.value("/restored"), QByteArray("token=first"));
        QWebEngineProfile other;
        QWebEnginePage isolated(&other);
        QVERIFY(load(isolated, "/isolated"));
        QVERIFY(cookies.contains("/isolated") && cookies.value("/isolated").isEmpty());
    }

    void media()
    {
        QWebEngineProfile profile;
        QWebEnginePage page(&profile);
        const auto fixture = qEnvironmentVariable("QT_PROBE_MEDIA");
        QVERIFY(QFile::exists(fixture));
        QSignalSpy loaded(&page, &QWebEnginePage::loadFinished);
        page.load(QUrl::fromLocalFile(fixture));
        QVERIFY(loaded.size() || loaded.wait(30000));
        QVERIFY(loaded.last().first().toBool());
        // runJavaScript cannot return a Promise. Report its result via the page.
        page.runJavaScript(R"(
            (async () => av1RoundTrip())().then(
                result => document.title = 'frames=' + result.frames,
                error => document.title = 'error=' + error
            );
        )");
        QTRY_VERIFY_WITH_TIMEOUT(page.title().startsWith("frames=")
                                 || page.title().startsWith("error="), 30000);
        QCOMPARE(page.title(), QString("frames=1"));
#ifdef Q_OS_WIN
        if (!qEnvironmentVariableIsSet("QT_PROBE_CONTROL")) {
            const auto bin = qEnvironmentVariable("QT_PROBE_SYSTEM_BIN");
            const auto script = qEnvironmentVariable("QT_PROBE_DLL_CHECK");
            QVERIFY(!bin.isEmpty() && !script.isEmpty());
            const QStringList args = {
                "-B", script, "--system-bin", bin, "--slot", "c160",
                "--browser", QString::number(QCoreApplication::applicationPid()),
                "--renderer", QString::number(page.renderProcessPid())
            };
            QCOMPARE(QProcess::execute(bin + "/python.exe", args), 0);
        }
#endif
    }

    void permissions()
    {
        using State = QWebEnginePermission::State;
        const auto type = QWebEnginePermission::PermissionType::Notifications;
        QWebEngineProfileBuilder builder;
        const auto data = directory.filePath("data");
        builder.setPersistentStoragePath(data);
        builder.setCachePath(directory.filePath("cache"));
        builder.setPersistentPermissionsPolicy(
                QWebEngineProfile::PersistentPermissionsPolicy::StoreOnDisk);
        {
            std::unique_ptr<QWebEngineProfile> profile(builder.createProfile("permissions"));
            QVERIFY(profile && !profile->isOffTheRecord());
            auto permission = profile->queryPermission(origin, type);
            QCOMPARE(permission.state(), State::Ask);
            permission.grant();
            QCOMPARE(profile->queryPermission(origin, type).state(), State::Granted);
            QWebEngineProfile other;
            QCOMPARE(other.queryPermission(origin, type).state(), State::Ask);
        }
        QTRY_VERIFY_WITH_TIMEOUT(QFile::exists(data + "/permissions.json"), 10000);
        std::unique_ptr<QWebEngineProfile> profile(builder.createProfile("permissions"));
        QVERIFY(profile);
        auto permission = profile->queryPermission(origin, type);
        QCOMPARE(permission.state(), State::Granted);
        permission.deny();
        QCOMPARE(profile->queryPermission(origin, type).state(), State::Denied);
        permission.reset();
        QCOMPARE(profile->queryPermission(origin, type).state(), State::Ask);
        QVERIFY(profile->listPermissionsForOrigin(origin).isEmpty());
    }

    void pushService()
    {
        QWebEngineProfileBuilder builder;
        builder.setPersistentStoragePath(directory.filePath("push-data"));
        builder.setCachePath(directory.filePath("push-cache"));
        std::unique_ptr<QWebEngineProfile> profile(builder.createProfile("push"));
        QVERIFY(profile && !profile->isOffTheRecord());
        QVERIFY(!profile->isPushServiceEnabled());
        QWebEngineProfile other;
        const auto type = QWebEnginePermission::PermissionType::Notifications;
        using State = QWebEnginePermission::State;
        // A local worker can query the profile without registering with a push server.
        for (int i = 0; i < 2; ++i) {
            profile->setPushServiceEnabled(true);
            QVERIFY(profile->isPushServiceEnabled());
            QVERIFY(!other.isPushServiceEnabled());
            auto permission = profile->queryPermission(origin, type);
            QCOMPARE(permission.state(), State::Ask);
            permission.grant();
            QCOMPARE(other.queryPermission(origin, type).state(), State::Ask);
            QWebEnginePage page(profile.get());
            QVERIFY(load(page, "/push"));
            page.runJavaScript(QStringLiteral(R"JS(
                (async () => {
                    await navigator.serviceWorker.register('/worker.js');
                    const registration = await navigator.serviceWorker.ready;
                    const sub = await registration.pushManager.getSubscription();
                    document.title = sub ? 'unexpected subscription' : 'no subscription';
                })().catch(error => document.title = 'error ' + error);
            )JS"));
            QTRY_VERIFY_WITH_TIMEOUT(page.title() != QString("test"), 15000);
            QCOMPARE(page.title(), QString("no subscription"));
            permission.deny();
            QCOMPARE(profile->queryPermission(origin, type).state(), State::Denied);
            permission.reset();
            QCOMPARE(profile->queryPermission(origin, type).state(), State::Ask);
            profile->setPushServiceEnabled(false);
            QVERIFY(!profile->isPushServiceEnabled());
        }
    }

    void devTools()
    {
        QWebEngineProfile profile;
        QWebEnginePage page(&profile);
        InspectorPage inspector(&profile);
        QVERIFY(load(page, "/inspected"));
        const bool control = qEnvironmentVariableIsSet("QT_PROBE_CONTROL");
        for (int attempt = 0; attempt < 2; ++attempt) {
            QSignalSpy loaded(&inspector, &QWebEnginePage::loadFinished);
            page.setDevToolsPage(&inspector);
            QCOMPARE(page.devToolsPage(), &inspector);
            QCOMPARE(inspector.inspectedPage(), &page);
            QVERIFY(loaded.size() || loaded.wait(30000));
            QVERIFY(loaded.last().first().toBool());
            QCOMPARE(inspector.url(), QUrl("devtools://devtools/bundled/inspector.html"));
            // Exercise the real embedder callback across both attachments.
            const auto marker = QString("inspector-%1").arg(attempt);
            inspector.runJavaScript(QString(R"(
                DevToolsAPI.sendMessageToEmbedder("getPreferences", [], prefs => {
                    if (prefs && typeof prefs === "object")
                        document.title = "%1";
                });
            )").arg(marker));
            QTRY_COMPARE_WITH_TIMEOUT(inspector.title(), marker, 15000);
            if (!control && !attempt) {
                inspector.runJavaScript(R"(
                    const ask = (name, args = []) => new Promise(resolve =>
                        DevToolsAPI.sendMessageToEmbedder(name, args, resolve));
                    const req = {service: "aidaService", path: "/invalid", method: "POST"};
                    Promise.all([ask("getHostConfig"), ask("getSyncInformation"),
                                 ask("canShowSurvey", ["probe"]),
                                 ask("dispatchHttpRequest", [req]),
                                 ask("dispatchHttpRequest", [{...req, streamId: 37}])])
                        .then(([cfg, sync, survey, normal, stream]) => {
                            if (cfg.isOffTheRecord && cfg.aidaAvailability.enabled === false &&
                                sync.isSyncActive === false && survey.canShowSurvey === false &&
                                normal.error === "Service not found" && stream.error === normal.error)
                                document.title = "services-unavailable";
                        });
                )");
                QTRY_COMPARE_WITH_TIMEOUT(inspector.title(), QString("services-unavailable"), 10000);
                inspector.destination = directory.filePath("chosen.txt");
                inspector.runJavaScript(R"(
                    DevToolsAPI.sendMessageToEmbedder("save",
                        ['https://example.invalid/suggested.txt', "saved", true, false]);
                )");
                QTRY_COMPARE_WITH_TIMEOUT(inspector.saves, 1, 10000);
                QCOMPARE(inspector.suggestion, QString("suggested.txt"));
                QFile saved(inspector.destination);
                QTRY_COMPARE_WITH_TIMEOUT(saved.size(), qint64(5), 10000);
                QVERIFY(saved.open(QIODevice::ReadOnly));
                QCOMPARE(saved.readAll(), QByteArray("saved"));
                saved.close();
                inspector.destination.clear();
                inspector.runJavaScript(R"(
                    DevToolsAPI.canceledSaveURL = () => document.title = "save-canceled";
                    DevToolsAPI.sendMessageToEmbedder("save",
                        ['https://example.invalid/suggested.txt', "overwrite", true, false]);
                )");
                QTRY_COMPARE_WITH_TIMEOUT(inspector.title(), QString("save-canceled"), 10000);
                QCOMPARE(inspector.saves, 2);
                QVERIFY(saved.open(QIODevice::ReadOnly));
                QCOMPARE(saved.readAll(), QByteArray("saved"));
            }
            page.setDevToolsPage(nullptr);
            QVERIFY(!page.devToolsPage());
            QVERIFY(!inspector.inspectedPage());
        }
        QVERIFY(load(page, "/after-inspector"));
    }

    void findAndPrint()
    {
        QWebEngineProfile profile;
        QWebEnginePage page(&profile);
        QWebEngineView view(&page);
        view.resize(600, 400);
        view.show();
        QVERIFY(QTest::qWaitForWindowExposed(&view));
        QVERIFY(load(page, "/print"));
        QSignalSpy found(&page, &QWebEnginePage::findTextFinished);
        page.findText("apricot");
        QVERIFY(found.size() || found.wait(10000));
        QCOMPARE(found.last().first().value<QWebEngineFindTextResult>().numberOfMatches(), 2);
        auto pdf = std::make_shared<QByteArray>();
        page.printToPdf([pdf](const QByteArray &bytes) { *pdf = bytes; });
        QTRY_VERIFY_WITH_TIMEOUT(!pdf->isEmpty(), 30000);
        QVERIFY(pdf->startsWith("%PDF-"));
        QSignalSpy printed(&page, &QWebEnginePage::pdfPrintingFinished);
        const auto path = directory.filePath("page.pdf");
        page.printToPdf(path);
        QVERIFY(printed.size() || printed.wait(30000));
        QVERIFY(printed.last().at(1).toBool());
        QFile file(path);
        QVERIFY(file.open(QIODevice::ReadOnly));
        QCOMPARE(file.read(5), QByteArray("%PDF-"));
    }

    void webChannel_data()
    {
        QTest::addColumn<int>("world");
        QTest::newRow("main") << 0;
        QTest::newRow("isolated") << 42;
    }

    void webChannel()
    {
        QFETCH(int, world);
        QWebEngineProfile profile;
        QObject bridge;
        QWebChannel channel;
        channel.registerObject("bridge", &bridge);
        QWebEnginePage page(&profile);
        page.setWebChannel(&channel, world);
        QVERIFY(load(page, "/channel"));
        QFile js(":/qtwebchannel/qwebchannel.js");
        QVERIFY(js.open(QIODevice::ReadOnly));
        page.runJavaScript(QString::fromUtf8(js.readAll()) + R"(
            new QWebChannel(qt.webChannelTransport, channel => {
                channel.objects.bridge.objectName = 'round trip';
            });)", world);
        QTRY_COMPARE_WITH_TIMEOUT(bridge.objectName(), QString("round trip"), 10000);
    }
};

QTEST_MAIN(ProfileTest)
#include "profile.moc"
