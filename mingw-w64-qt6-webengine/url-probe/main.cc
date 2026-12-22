// Exercise Qt's URL scheme class together with the patched Chromium URL library.
#include <algorithm>
#include <cstdio>
#include <string>
#include <string_view>
#include <vector>

#include "base/check.h"
#include "base/command_line.h"
#include "qwebengineurlscheme.h"
#include "url/gurl.h"
#include "url/origin.h"
#include "url/url_util_qt.h"
#if defined(QT_PROBE_SHARED_ENGINE)
#include "base/at_exit.h"
#include "ipc/ipc_listener.h"
#include "loaded_dll.h"
#include "mojo/core/embedder/embedder.h"
#include "mojo/public/cpp/system/message_pipe.h"
#include "v8/include/v8-initialization.h"
#include "v8/include/v8-version.h"
#endif

int main() {
#if defined(QT_PROBE_SHARED_ENGINE)
  static_assert(V8_MAJOR_VERSION == 16 && V8_EMBEDDER_DATA_ARRAY_SIZE == 40);
  CHECK(std::string_view(v8::V8::GetVersion()).starts_with("16.0.141.27"));
  base::AtExitManager at_exit;
  base::CommandLine::Init(0, nullptr);
  mojo::core::Init();
  mojo::MessagePipe pipe;
  CHECK(pipe.handle0.is_valid() && pipe.handle1.is_valid());
  struct Listener final : IPC::Listener {};
  CHECK(Listener().ToDebugString() == "IPC::Listener");
  CheckLoadedDll(L"base-c160.dll");
  CheckLoadedDll(L"ipc-c160.dll");
  CheckLoadedDll(L"libv8-c160.dll");
  CheckLoadedDll(L"mojo_core_embedder-c160.dll");
  std::puts("PASS shared V8, base, IPC and Mojo");
#endif
  using Scheme = QWebEngineUrlScheme;
  using Custom = url::CustomScheme;

  // Built-in, incomplete and duplicate registrations must leave the registry
  // unchanged. The Qt warnings for these three calls are expected.
  Scheme::registerScheme(Scheme("https"));
  CHECK(Scheme::schemeByName("https").name().isEmpty());
  Scheme host("TeSt-Host");
  host.setSyntax(Scheme::Syntax::HostAndPort);
  Scheme::registerScheme(host);
  CHECK(Scheme::schemeByName("test-host").name().isEmpty());
  host.setDefaultPort(8123);
  host.setFlags(Scheme::SecureScheme | Scheme::ServiceWorkersAllowed |
                Scheme::CorsEnabled | Scheme::FetchApiAllowed);
  Scheme::registerScheme(host);
  Scheme::registerScheme(Scheme("test-host"));
  CHECK(Scheme::schemeByName("TEST-HOST") == host);

  Scheme path("test-path");
  path.setFlags(Scheme::LocalScheme);
  Scheme::registerScheme(path);
  Scheme isolated("test-isolated");
  isolated.setFlags(Scheme::NoAccessAllowed);
  Scheme::registerScheme(isolated);
  CHECK(Custom::GetSchemes().size() == 3);
  std::puts("PASS Qt registration, duplicates, name normalization and port validation");

  base::CommandLine child(base::CommandLine::NO_PROGRAM);
  Custom::SaveSchemes(&child);
  Custom::ClearSchemes();
  CHECK(Scheme::schemeByName("test-host").name().isEmpty());
  Custom::LoadSchemes(&child);
  CHECK(Scheme::schemeByName("test-host") == host);
  CHECK(Scheme::schemeByName("test-path") == path);
  CHECK(Scheme::schemeByName("test-isolated") == isolated);
  std::puts("PASS command-line serialization of syntax, ports and flags");

  std::vector<std::string> workers;
  Custom::RegisterSchemes(workers);
  url::LockSchemeRegistries();
  CHECK(workers.size() == 1 && workers.front() == "test-host");
  CHECK(std::ranges::contains(url::GetSecureSchemes(), "test-host"));
  CHECK(std::ranges::contains(url::GetCorsEnabledSchemes(), "test-host"));
  CHECK(std::ranges::contains(url::GetLocalSchemes(), "test-path"));
  CHECK(url::Origin::Create(GURL("test-isolated:page")).opaque());
  CHECK(!url::Origin::Create(GURL("test-path:page")).opaque());
  CHECK(url::Origin::Create(GURL("unknown:page")).opaque());
  const GURL page("test-host://Example.org:8123/a");
  CHECK(page.is_valid() && page.IsCustom());
  CHECK(page.spec() == "test-host://example.org/a");
  CHECK(page.EffectiveIntPort() == 8123);
  CHECK(url::Origin::Create(page).IsSameOriginWith(GURL("test-host://example.org/b")));
  CHECK(!url::Origin::Create(page).IsSameOriginWith(GURL("test-host://other.org/b")));
  CHECK(!url::Origin::Create(page).IsSameOriginWith(GURL("test-host://example.org:9000/b")));
  CHECK(GURL("test-path:page").Resolve("next").spec() == "test-path:next");
  std::puts("PASS Chromium URL parsing, origins, resolution and scheme lists");
}
