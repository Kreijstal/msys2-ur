// Chromium's HTTP job, in-memory cookie store and Qt's Mojo policy interface.
#include <cstdio>
#include <memory>
#include <string>
#include <utility>

#include "base/at_exit.h"
#include "base/check.h"
#include "base/command_line.h"
#include "base/feature_list.h"
#include "base/functional/bind.h"
#include "base/i18n/icu_util.h"
#include "base/run_loop.h"
#include "base/task/single_thread_task_executor.h"
#include "base/task/thread_pool/thread_pool_instance.h"
#include "mojo/core/embedder/embedder.h"
#include "mojo/public/cpp/bindings/callback_helpers.h"
#include "mojo/public/cpp/bindings/receiver.h"
#include "mojo/public/cpp/bindings/remote.h"
#include "net/base/isolation_info.h"
#include "net/base/network_change_notifier.h"
#include "net/cookies/cookie_store.h"
#include "net/http/http_response_headers.h"
#include "net/proxy_resolution/configured_proxy_resolution_service.h"
#include "net/traffic_annotation/network_traffic_annotation_test_helper.h"
#include "net/url_request/url_request.h"
#include "net/url_request/url_request_context.h"
#include "net/url_request/url_request_context_builder.h"
#include "services/network/public/mojom/qt_cookie_filter.mojom.h"
#include "url/gurl.h"
#include "url/origin.h"

namespace {
using Filter = network::mojom::CookieRemoteAccessFilter;

class Policy final : public Filter {
 public:
  explicit Policy(GURL first_party) : first_party_(first_party) {}

  void AllowedAccess(const GURL& url, const GURL& first_party,
                     AllowedAccessCallback reply) override {
    CHECK(first_party == first_party_);
    CHECK(url.GetWithoutFilename() == first_party_);
    ++calls;
    std::move(reply).Run(url.path() != "/deny");
  }

  int calls = 0;
 private:
  const GURL first_party_;
};

class Request final : public net::URLRequest::Delegate {
 public:
  std::string Run(net::URLRequestContext& context, const GURL& url) {
    auto request = context.CreateRequest(
        url, net::DEFAULT_PRIORITY, this, TRAFFIC_ANNOTATION_FOR_TESTS,
        net::handles::kInvalidNetworkHandle);
    request->set_site_for_cookies(net::SiteForCookies::FromUrl(url));
    request->set_isolation_info(
        net::IsolationInfo::CreateForInternalRequest(url::Origin::Create(url)));
    request->Start();
    done_.Run();
    return observed_;
  }

  void OnResponseStarted(net::URLRequest* request, int error) override {
    CHECK(error == net::OK);
    CHECK(request->GetResponseCode() == 200);
    observed_ = request->response_headers()->GetNormalizedHeader("X-Observed").value();
    done_.Quit();
  }
  void OnReadCompleted(net::URLRequest*, int) override { NOTREACHED(); }

 private:
  std::string observed_;
  base::RunLoop done_;
};

void Exercise(const GURL& origin) {
  CHECK(origin.is_valid() && origin.host() == "127.0.0.1");
  net::URLRequestContextBuilder builder;
  builder.DisableHttpCache();
  builder.set_proxy_resolution_service(net::ConfiguredProxyResolutionService::CreateDirect());
  auto context = builder.Build();
  Policy policy(origin);
  mojo::Remote<Filter> remote;
  mojo::Receiver<Filter> receiver(&policy, remote.BindNewPipeAndPassReceiver());
  context->cookie_store()->SetQtCookieFilter(base::BindRepeating(
      [](mojo::Remote<Filter>* remote, const GURL& url, const GURL& first_party,
         base::OnceCallback<void(bool)> reply) {
        (*remote)->AllowedAccess(
            url, first_party,
            mojo::WrapCallbackWithDefaultInvokeIfNotRun(std::move(reply), false));
      },
      base::Unretained(&remote)));

  CHECK(Request().Run(*context, origin.Resolve("/set")) == "empty");
  CHECK(Request().Run(*context, origin.Resolve("/read")) == "qt=accepted");
  CHECK(Request().Run(*context, origin.Resolve("/deny")) == "empty");
  CHECK(Request().Run(*context, origin.Resolve("/read")) == "qt=accepted");
  CHECK(policy.calls == 6);
  receiver.reset();
  CHECK(Request().Run(*context, origin.Resolve("/deny")) == "empty");
  context->cookie_store()->SetQtCookieFilter({});
  CHECK(Request().Run(*context, origin.Resolve("/read")) == "qt=accepted");
  std::puts("PASS first-party origin, allowed and denied cookie reads and writes, disconnect and removal");
}
}  // namespace

int main(int argc, char** argv) {
  CHECK(argc == 2);
  base::AtExitManager at_exit;
  base::CommandLine::Init(argc, argv);
  base::FeatureList::InitInstance("", "");
  base::SingleThreadTaskExecutor executor(base::MessagePumpType::IO);
  base::ThreadPoolInstance::CreateAndStartWithDefaultParams("QtCookieProbe");
  CHECK(base::i18n::InitializeICU());
  mojo::core::Init();
  auto notifier = net::NetworkChangeNotifier::CreateMockIfNeeded();
  Exercise(GURL(argv[1]));
  base::ThreadPoolInstance::Get()->Shutdown();
}
