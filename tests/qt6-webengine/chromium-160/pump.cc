// Use the class extracted from the patched Qt source and Qt's actual scheduler.
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <limits>
#include <memory>
#include <thread>
#include <utility>

#include <QCoreApplication>
#include <QDeadlineTimer>
#include <QEventLoop>
#include <QScopedValueRollback>
#include <QTimer>

#include "api/qwebenginemessagepumpscheduler_p.h"
#include "base/at_exit.h"
#include "base/check.h"
#include "base/command_line.h"
#include "base/message_loop/message_pump.h"
#include "base/run_loop.h"
#include "base/task/single_thread_task_executor.h"
#include "base/task/single_thread_task_runner.h"
#include "base/test/bind.h"
#include "base/time/time.h"
#include "loaded_dll.h"

namespace QtWebEngineCore {
#include "pump.inc"
}  // namespace QtWebEngineCore

int main(int argc, char** argv) {
  QCoreApplication app(argc, argv);
  base::AtExitManager at_exit;
  base::CommandLine::Init(argc, argv);
  CheckLoadedDll(L"base-c160.dll");
  CheckLoadedDll(L"Qt6Core.dll");
  int progress = 0;
  auto advance = [&](int expected) {
    CHECK_EQ(progress, expected);
    ++progress;
  };
  {
    base::SingleThreadTaskExecutor executor(
        std::make_unique<QtWebEngineCore::MessagePumpForUIQt>());
    auto runner = base::SingleThreadTaskRunner::GetCurrentDefault();
    runner->PostTask(
        FROM_HERE, base::BindLambdaForTesting([&] {
          advance(0);
          base::RunLoop loop(base::RunLoop::Type::kNestableTasksAllowed);
          runner->PostDelayedTask(FROM_HERE, base::BindLambdaForTesting([&] {
                                    advance(1);
                                    loop.Quit();
                                  }),
                                  base::Milliseconds(15));
          loop.Run();
          advance(2);
          runner->PostDelayedTask(
              FROM_HERE, base::BindLambdaForTesting([&] {
                advance(3);
                std::thread worker([&] {
                  runner->PostTask(FROM_HERE, base::BindLambdaForTesting([&] {
                                     advance(4);
                                     app.quit();
                                   }));
                });
                worker.join();
              }),
              base::Milliseconds(15));
        }));
    QTimer::singleShot(5000, &app, [&] { app.exit(1); });
    const int status = app.exec();
    CHECK_EQ(status, 0);
    CHECK_EQ(progress, 5);
    runner->PostTask(FROM_HERE,
                     base::BindLambdaForTesting([&] { ++progress; }));
    base::RunLoop().RunUntilIdle();
    CHECK_EQ(progress, 6);
    runner->PostDelayedTask(FROM_HERE,
                            base::BindLambdaForTesting([&] { ++progress; }),
                            base::Seconds(60));
  }
  QCoreApplication::processEvents();
  CHECK_EQ(progress, 6);
  std::puts(
      "PASS Qt wakeup, nested and delayed work, cross-thread post, shutdown");
}
