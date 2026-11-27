#include <cstdio>
#include <optional>
#include <string>

#include "base/at_exit.h"
#include "base/command_line.h"
#include "base/i18n/case_conversion.h"
#include "base/i18n/icu_util.h"
#include "base/json/json_reader.h"
#include "base/json/json_writer.h"
#include "base/run_loop.h"
#include "base/strings/utf_string_conversions.h"
#include "base/task/single_thread_task_executor.h"
#include "base/task/thread_pool.h"
#include "base/task/thread_pool/thread_pool_instance.h"
#include "mojo/core/embedder/embedder.h"
#include "mojo/public/cpp/system/message_pipe.h"
#include "mojo/public/cpp/system/wait.h"

int main(int argc, char** argv) {
  base::AtExitManager at_exit;
  base::CommandLine::Init(argc, argv);
  base::SingleThreadTaskExecutor executor;
  base::ThreadPoolInstance::CreateAndStartWithDefaultParams("smoke");
  mojo::core::Init();
  int ok = 0;

  base::RunLoop loop;
  bool ran = false;
  base::ThreadPool::PostTaskAndReply(
      FROM_HERE, base::BindOnce([](bool* r) { *r = true; }, &ran),
      loop.QuitClosure());
  loop.Run();
  if (ran) { std::puts("thread pool: ok"); ok++; }

  mojo::MessagePipe pipe;
  const std::string sent = "hello mojo";
  mojo::WriteMessageRaw(pipe.handle0.get(), sent.data(), sent.size(), nullptr,
                        0, MOJO_WRITE_MESSAGE_FLAG_NONE);
  mojo::Wait(pipe.handle1.get(), MOJO_HANDLE_SIGNAL_READABLE);
  std::vector<uint8_t> got;
  mojo::ReadMessageRaw(pipe.handle1.get(), &got, nullptr,
                       MOJO_READ_MESSAGE_FLAG_NONE);
  if (std::string(got.begin(), got.end()) == sent) { std::puts("mojo pipe: ok"); ok++; }

  auto v = base::JSONReader::Read(R"({"a":[1,2,{"b":true}]})",
                                  base::JSON_PARSE_RFC);
  std::optional<std::string> out = v ? base::WriteJson(*v) : std::nullopt;
  if (out == R"({"a":[1,2,{"b":true}]})") {
    std::puts("json: ok"); ok++;
  }

  if (base::i18n::InitializeICU() &&
      base::i18n::ToUpper(u"straße") == u"STRASSE") {
    std::puts("icu: ok"); ok++;
  }

  base::ThreadPoolInstance::Get()->Shutdown();
  std::printf("%s %d/4\n", ok == 4 ? "PASS" : "FAIL", ok);
  return ok == 4 ? 0 : 1;
}
