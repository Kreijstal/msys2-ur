// Exercise Qt's actual WebChannel and page IPC contracts on a local Mojo pipe.
#include <cstdint>
#include <cstdio>
#include <string>
#include <utility>
#include <vector>

#include <QtCore/QByteArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>

#include "base/at_exit.h"
#include "base/check.h"
#include "base/command_line.h"
#include "base/functional/bind.h"
#include "base/run_loop.h"
#include "base/task/single_thread_task_executor.h"
#include "mojo/core/embedder/embedder.h"
#include "mojo/public/cpp/bindings/receiver.h"
#include "mojo/public/cpp/bindings/remote.h"
#include "qtwebengine/browser/qtwebchannel.mojom.h"
#include "qtwebengine/browser/qtwebenginepage.mojom.h"
#if defined(_WIN32)
#include "loaded_dll.h"
#endif

namespace {
using Transport = qtwebchannel::mojom::WebChannelTransportRender;
using Page = qtwebenginepage::mojom::WebEnginePageRenderFrame;

class WebChannel final : public Transport {
 public:
  void SetWorldId(uint32_t value) override { world = value; }
  void ResetWorldId() override { world = 0; }
  void DispatchWebChannelMessage(const std::vector<uint8_t>& json,
                                 uint32_t world_id) override {
    CHECK(world_id == world);
    const auto bytes = QByteArray(reinterpret_cast<const char*>(json.data()),
                                  json.size());
    const QJsonDocument doc = QJsonDocument::fromJson(bytes);
    CHECK(doc.isObject());
    last = doc.object();
  }
  uint32_t world = 0;
  QJsonObject last;
};

class RenderFrame final : public Page {
 public:
  void SetBackgroundColor(uint32_t value) override { color = value; }
  void FetchDocumentMarkup(uint64_t id, FetchDocumentMarkupCallback reply) override {
    std::move(reply).Run(id, "<p>Qt</p>");
  }
  void FetchDocumentInnerText(uint64_t id, FetchDocumentInnerTextCallback reply) override {
    std::move(reply).Run(id, "Qt");
  }
  uint32_t color = 0;
};
}  // namespace

int main(int argc, char** argv) {
  base::AtExitManager at_exit;
  base::CommandLine::Init(argc, argv);
  base::SingleThreadTaskExecutor executor;
  mojo::core::Init();
#if defined(_WIN32)
  CheckLoadedDll(L"base-c160.dll");
  CheckLoadedDll(L"mojo_core_embedder-c160.dll");
#endif
  WebChannel channel;
  mojo::Remote<Transport> remote;
  mojo::Receiver<Transport> receiver(&channel, remote.BindNewPipeAndPassReceiver());
  QJsonObject message;
  message.insert(QStringLiteral("text"), QStringLiteral("Grüße 世界"));
  message.insert(QStringLiteral("answer"), 42);
  const auto json = QJsonDocument(message).toJson(QJsonDocument::Compact);
  remote->SetWorldId(17);
  remote->DispatchWebChannelMessage(std::vector<uint8_t>(json.begin(), json.end()), 17);
  remote.FlushForTesting();
  CHECK(channel.world == 17 && channel.last == message);
  remote->ResetWorldId();
  remote.FlushForTesting();
  CHECK(channel.world == 0);
  std::puts("PASS WebChannel world selection, Unicode JSON and reset");

  RenderFrame frame;
  mojo::Remote<Page> page;
  mojo::Receiver<Page> page_receiver(&frame, page.BindNewPipeAndPassReceiver());
  page->SetBackgroundColor(0xff123456);
  constexpr uint64_t kRequest = (uint64_t{1} << 53) + 1;
  for (bool markup : {true, false}) {
    base::RunLoop loop;
    auto reply = base::BindOnce(
        [](base::OnceClosure done, bool markup, uint64_t id, const std::string& data) {
          CHECK(id == kRequest);
          CHECK(data == (markup ? "<p>Qt</p>" : "Qt"));
          std::move(done).Run();
        },
        loop.QuitClosure(), markup);
    if (markup) {
      page->FetchDocumentMarkup(kRequest, std::move(reply));
    } else {
      page->FetchDocumentInnerText(kRequest, std::move(reply));
    }
    loop.Run();
  }
  CHECK(frame.color == 0xff123456);
  std::puts("PASS page color, 64-bit request IDs and both response callbacks");
}
