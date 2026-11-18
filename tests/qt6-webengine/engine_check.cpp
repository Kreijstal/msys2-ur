// Loads tests/v8-chromium/engine.html in Qt WebEngine and reports which
// renderer processes loaded the shared V8 DLL named on the command line.
#include <QCoreApplication>
#include <QGuiApplication>
#include <QProcess>
#include <QTimer>
#include <QUrl>
#include <QWebEnginePage>
#include <cstdio>

int main(int argc, char **argv)
{
    if (argc != 3) {
        std::fprintf(stderr, "usage: engine_check <engine.html> <v8 dll name>\n");
        return 2;
    }
    qputenv("QTWEBENGINE_CHROMIUM_FLAGS",
            "--js-flags=--expose-gc --disable-gpu " + qgetenv("QTWEBENGINE_CHROMIUM_FLAGS"));
    QGuiApplication app(argc, argv);
    const QString page_path = QString::fromLocal8Bit(argv[1]);
    const QString v8_dll = QString::fromLocal8Bit(argv[2]);
    QWebEnginePage page;
    QString result;
    int code = 1;

    auto finish = [&] {
        // The renderers are still alive here, with their modules loaded.
        QProcess tasklist;
        tasklist.start("tasklist", {"/m", v8_dll, "/fi", "imagename eq QtWebEngineProcess.exe"});
        tasklist.waitForFinished();
        const QString modules = QString::fromLocal8Bit(tasklist.readAllStandardOutput());
        std::printf("%s\n%s", qPrintable(result), qPrintable(modules));
        const bool loaded = modules.contains("QtWebEngineProcess.exe");
        code = result.startsWith("PASS") && loaded ? 0 : 1;
        app.quit();
    };
    QTimer poll;
    QObject::connect(&poll, &QTimer::timeout, [&] {
        page.runJavaScript("document.body ? document.body.textContent : ''",
                           [&](const QVariant &value) {
            const QString text = value.toString();
            if (text.startsWith("PASS") || text.startsWith("FAIL")) {
                poll.stop();
                result = text;
                finish();
            }
        });
    });
    QObject::connect(&page, &QWebEnginePage::loadFinished, [&](bool ok) {
        if (!ok) {
            result = "FAIL: page did not load";
            finish();
            return;
        }
        poll.start(200);
    });
    QTimer::singleShot(60000, [&] {
        if (result.isEmpty())
            result = "FAIL: timeout";
        finish();
    });
    page.load(QUrl::fromLocalFile(page_path));
    app.exec();
    return code;
}
