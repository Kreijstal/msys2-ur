// Checks for the parts of Qt WebEngine that touch the shared engine: input, schemes, WebGL and the PDF viewer.
#include <QApplication>
#include <QBuffer>
#include <QFile>
#include <QPointingDevice>
#include <QProcess>
#include <QSignalSpy>
#include <QTemporaryDir>
#include <QTest>
#include <QWebEngineLoadingInfo>
#include <QWebEnginePage>
#include <QWebEngineProfile>
#include <QWebEngineSettings>
#include <QWebEngineUrlRequestJob>
#include <QWebEngineUrlScheme>
#include <QWebEngineUrlSchemeHandler>
#include <QWebEngineView>

#include <functional>
#include <memory>

class LoggedPage : public QWebEnginePage
{
public:
    using QWebEnginePage::QWebEnginePage;
    void javaScriptConsoleMessage(JavaScriptConsoleMessageLevel level, const QString &text, int line,
                                  const QString &source) override
    {
        if (level == ErrorMessageLevel)
            errors << text + " " + source + ":" + QString::number(line);
    }
    QStringList errors;
};

class Handler : public QWebEngineUrlSchemeHandler
{
public:
    void requestStarted(QWebEngineUrlRequestJob *job) override
    {
        auto *data = new QBuffer(job);
        const bool json = job->requestUrl().path() == "/data";
        data->setData(json ? "{\"n\":7}" : "<!doctype html><title>custom</title>");
        job->reply(json ? "application/json" : "text/html", data);
    }
};

class EngineProbe : public QObject
{
    Q_OBJECT
    QTemporaryDir directory;

    QVariant js(QWebEnginePage &page, const QString &code)
    {
        auto done = std::make_shared<bool>(false);
        auto value = std::make_shared<QVariant>();
        page.runJavaScript(code, [=](const QVariant &v) { *value = v; *done = true; });
        return QTest::qWaitFor([&] { return *done; }, 15000) ? *value : QVariant("timeout");
    }

    bool loadHtml(QWebEnginePage &page, const QString &html, const QUrl &base = {})
    {
        QSignalSpy loaded(&page, &QWebEnginePage::loadFinished);
        page.setHtml(html, base);
        return (loaded.size() || loaded.wait(30000)) && loaded.last().first().toBool();
    }

    bool load(QWebEnginePage &page, const QUrl &url)
    {
        QSignalSpy loaded(&page, &QWebEnginePage::loadFinished);
        page.load(url);
        return (loaded.size() || loaded.wait(30000)) && loaded.last().first().toBool();
    }

    static int redPixels(QWidget &view)
    {
        const QImage image = view.grab().toImage().convertToFormat(QImage::Format_RGB32);
        int n = 0;
        for (int y = 0; y < image.height(); ++y)
            for (int x = 0; x < image.width(); ++x) {
                const QRgb p = image.pixel(x, y);
                n += qRed(p) > 200 && qGreen(p) < 60 && qBlue(p) < 60;
            }
        return n;
    }

private slots:
    void input()
    {
        QWebEngineProfile profile;
        LoggedPage page(&profile);
        QWebEngineView view(&page);
        view.resize(600, 400);
        view.show();
        view.activateWindow();
        QVERIFY(QTest::qWaitForWindowExposed(&view));
        QVERIFY(loadHtml(page, R"(<!doctype html><body style="margin:0;height:3000px">
            <input id=i style="position:absolute;left:0;top:0;width:300px;height:40px">
            <div id=d style="position:absolute;left:0;top:100px;width:300px;height:100px;touch-action:none"></div>
            <script>var log=[];
            i.onkeydown=e=>log.push(e.key+'/'+e.code);
            d.onpointerdown=e=>log.push(e.pointerType+':'+Math.round(e.offsetX)+','+Math.round(e.offsetY));
            for (const t of ['touchstart','touchend','pointercancel']) d.addEventListener(t, e=>log.push(t));
            </script>)"));
        QWidget *target = view.focusProxy();
        QVERIFY(target);
        // Chromium drops input until the page's first frame is on screen.
        QVERIFY(QTest::qWaitFor([&] {
            QTest::mouseClick(target, Qt::LeftButton, {}, {20, 20});
            QTest::qWait(300);
            return js(page, "document.activeElement.id").toString() == "i";
        }, 10000));
        QTest::keyClicks(target, "aB3");
        QTest::keyClick(target, Qt::Key_Left);
        QTest::keyClick(target, Qt::Key_Backspace);
        QTRY_COMPARE_WITH_TIMEOUT(js(page, "i.value").toString(), QString("a3"), 10000);
        const auto keys = js(page, "log.join(' ')").toString();
        qInfo() << "keys" << keys;
        QVERIFY(keys.contains("a/KeyA") && keys.contains("ArrowLeft/ArrowLeft") && keys.contains("Backspace/Backspace"));
        js(page, "log.length=0");
        QTest::mouseClick(target, Qt::LeftButton, {}, {50, 130});
        std::unique_ptr<QPointingDevice> touch(QTest::createTouchDevice());
        // Only the top-level widget has a native window to send touches to.
        const QPoint point = target->mapTo(&view, QPoint(60, 140));
        QTest::touchEvent(view.windowHandle(), touch.get()).press(1, point);
        QTest::touchEvent(view.windowHandle(), touch.get()).release(1, point);
        const bool touched = QTest::qWaitFor([&] { return js(page, "log.join(' ')").toString().contains("touch:60,40"); }, 10000);
        qInfo() << "pointer events" << js(page, "log.join(' ')").toString() << "target" << target << target->testAttribute(Qt::WA_AcceptTouchEvents);
        QVERIFY(touched);
        QVERIFY(js(page, "log.join(' ')").toString().contains("mouse:50,30"));
        QWheelEvent wheel({200, 300}, target->mapToGlobal(QPointF(200, 300)), {0, -120}, {0, -120}, {}, {},
                          Qt::NoScrollPhase, false);
        QApplication::sendEvent(target, &wheel);
        QTRY_VERIFY_WITH_TIMEOUT(js(page, "scrollY").toInt() > 0, 10000);
        QCOMPARE(page.errors, QStringList());
    }

    void schemes()
    {
        QWebEngineProfile profile;
        Handler handler;
        profile.installUrlSchemeHandler("probe", &handler);
        LoggedPage page(&profile);
        QVERIFY(load(page, QUrl("probe://host/page")));
        QTRY_COMPARE_WITH_TIMEOUT(page.title(), QString("custom"), 10000);
        QCOMPARE(js(page, "location.origin").toString(), QString("probe://host"));
        QCOMPARE(js(page, "isSecureContext").toBool(), true);
        page.runJavaScript("fetch('/data').then(r=>r.json()).then(j=>document.title='n='+j.n,e=>document.title=''+e)");
        QTest::qWaitFor([&] { return page.title() != "custom"; }, 10000);
        qInfo() << page.title() << page.errors;
        QTRY_COMPARE_WITH_TIMEOUT(page.title(), QString("n=7"), 10000);
        QVERIFY(load(page, QUrl("qrc:/probe.html")));
        QTRY_COMPARE_WITH_TIMEOUT(page.title(), QString("from qrc"), 10000);
        QVERIFY(!load(page, QUrl("unknown-scheme://host/")));
    }

    void webgl()
    {
        QWebEngineProfile profile;
        LoggedPage page(&profile);
        QWebEngineView view(&page);
        view.resize(400, 300);
        const bool noGpu = qEnvironmentVariableIsSet("QT_PROBE_NO_GPU");
        if (!noGpu)
            view.show();
        QVERIFY(loadHtml(page, "<body style='margin:0'><canvas id=c width=400 height=300></canvas>"));
        for (const auto *type : {"webgl", "webgl2"}) {
            const auto result = js(page, QString(R"((()=>{const c=document.createElement('canvas');
                c.width=400;c.height=300;const g=c.getContext('%1',{preserveDrawingBuffer:true});if(!g)return 'none';
                g.clearColor(1,0,0,1);g.clear(g.COLOR_BUFFER_BIT);document.body.replaceChildren(c);
                const p=new Uint8Array(4);g.readPixels(5,5,1,1,g.RGBA,g.UNSIGNED_BYTE,p);
                return g.getParameter(g.VERSION)+' '+p.join()})())").arg(type)).toString();
            qInfo() << type << result;
            QVERIFY(result.endsWith("255,0,0,255"));
        }
        // Qt cannot show GPU output on a software adapter, so only the drawing itself is checked there.
        if (noGpu)
            qInfo() << "not checking WebGL on screen: this machine has no GPU";
        else
            QTRY_VERIFY_WITH_TIMEOUT(redPixels(view) > 50000, 15000);
    }

    void pdf()
    {
        QWebEngineProfile profile;
        LoggedPage page(&profile);
        page.settings()->setAttribute(QWebEngineSettings::PluginsEnabled, true);
        page.settings()->setAttribute(QWebEngineSettings::PdfViewerEnabled, true);
        page.settings()->setAttribute(QWebEngineSettings::PrintElementBackgrounds, true);
        QWebEngineView view(&page);
        view.resize(900, 700);
        view.show();
        QVERIFY(loadHtml(page, "<body style='margin:0'><p>apricot</p>"
                               "<div style='background:#f00;width:500px;height:500px'></div>"));
        const auto path = directory.filePath("red.pdf");
        QSignalSpy printed(&page, &QWebEnginePage::pdfPrintingFinished);
        page.printToPdf(path);
        QVERIFY((printed.size() || printed.wait(30000)) && printed.last().at(1).toBool());
        QVERIFY(loadHtml(page, "<body>blank"));
        QTRY_COMPARE_WITH_TIMEOUT(redPixels(view), 0, 15000);
        QVERIFY(load(page, QUrl::fromLocalFile(path)));
        const bool drawn = QTest::qWaitFor([&] { return redPixels(view) > 20000; }, 30000);
        view.grab().save("pdf-view.png");
        if (!drawn)
            view.screen()->grabWindow(view.winId()).save("pdf-screen.png");
        qInfo() << "viewer" << js(page, R"((()=>{const o=[];const walk=(n,d)=>{for(const e of n.children||[]){
            const r=e.getBoundingClientRect();o.push(' '.repeat(d)+e.localName+'#'+e.id+' '+r.width+'x'+r.height);
            if(d<4)walk(e,d+1);if(e.shadowRoot&&d<4)walk(e.shadowRoot,d+1)}};walk(document,0);
            return location+' '+document.contentType+'\n'+o.slice(0,60).join('\n')})())").toString().toUtf8().constData();
        qInfo() << "red pixels" << redPixels(view) << page.errors;
        QVERIFY(drawn);
        QCOMPARE(page.errors, QStringList());
    }
};

// Shows which objects get touch events (set QT_PROBE_TOUCH).
class TouchLog : public QObject
{
    bool eventFilter(QObject *o, QEvent *e) override
    {
        if (e->type() == QEvent::TouchBegin || e->type() == QEvent::TouchEnd || e->type() == QEvent::TouchUpdate
            || e->type() == QEvent::TouchCancel)
            qInfo() << "touch to" << o << static_cast<QTouchEvent *>(e)->points();
        return false;
    }
};

int main(int argc, char **argv)
{
    QWebEngineUrlScheme scheme("probe");
    scheme.setSyntax(QWebEngineUrlScheme::Syntax::Host);
    scheme.setFlags(QWebEngineUrlScheme::SecureScheme | QWebEngineUrlScheme::CorsEnabled
                    | QWebEngineUrlScheme::FetchApiAllowed);
    QWebEngineUrlScheme::registerScheme(scheme);
    QApplication app(argc, argv);
    TouchLog touchLog;
    if (qEnvironmentVariableIsSet("QT_PROBE_TOUCH"))
        app.installEventFilter(&touchLog);
    EngineProbe test;
    return QTest::qExec(&test, argc, argv);
}
#include "engineprobe.moc"
