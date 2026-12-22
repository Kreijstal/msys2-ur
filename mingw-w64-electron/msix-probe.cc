// Read-only check of the MinGW WinRT declarations used by Electron's updater.
// The optional argument names an installed package in the current user profile.
#include "shell/browser/api/msix_mingw.h"

#include <roapi.h>
#include <winstring.h>

#include <cstdio>
#include <memory>

namespace {
using namespace electron::msix;
using Microsoft::WRL::ComPtr;
using ABI::Windows::Management::Deployment::IPackageManager;
using ABI::Windows::ApplicationModel::IPackage;
using Handler = ABI::Windows::Foundation::IAsyncOperationWithProgressCompletedHandler<
    ABI::Windows::Management::Deployment::DeploymentResult*,
    ABI::Windows::Management::Deployment::DeploymentProgress>;

#define REQUIRE_OK(call) do {                                              \
  HRESULT result = (call);                                                 \
  if (FAILED(result)) {                                                    \
    std::fprintf(stderr, "%s returned %#lx\n", #call, result);              \
    return 1;                                                              \
  }                                                                        \
} while (false)

HRESULT Activate(const wchar_t* name, IInspectable** instance) {
  HSTRING_HEADER header;
  HSTRING id = nullptr;
  HRESULT hr = WindowsCreateStringReference(name, wcslen(name), &header, &id);
  return FAILED(hr) ? hr : RoActivateInstance(id, instance);
}

int Run(const wchar_t* name) {
  ComPtr<IInspectable> factory;
  REQUIRE_OK(Activate(RuntimeClass_Windows_Management_Deployment_PackageManager,
                      &factory));
  ComPtr<IPackageManager> manager;
  ComPtr<IPackageManager5> registration;
  ComPtr<IPackageManager9> deployment;
  REQUIRE_OK(factory.As(&manager));
  REQUIRE_OK(manager.As(&registration));
  REQUIRE_OK(manager.As(&deployment));

  ComPtr<IInspectable> instance;
  REQUIRE_OK(Activate(RuntimeClass_Windows_Management_Deployment_AddPackageOptions,
                      &instance));
  ComPtr<IAddPackageOptions> options;
  REQUIRE_OK(instance.As(&options));
  // These setters only affect the local options object. Never start a deployment.
#define CHECK_OPTION(field) do {                                           \
  boolean value = false;                                                   \
  REQUIRE_OK(options->put_##field(true));                                  \
  REQUIRE_OK(options->get_##field(&value));                                \
  if (!value) return 2;                                                    \
  REQUIRE_OK(options->put_##field(false));                                 \
  REQUIRE_OK(options->get_##field(&value));                                \
  if (value) return 3;                                                     \
} while (false)
  CHECK_OPTION(DeveloperMode);
  CHECK_OPTION(ForceAppShutdown);
  CHECK_OPTION(ForceTargetAppShutdown);
  CHECK_OPTION(ForceUpdateFromAnyVersion);
  CHECK_OPTION(DeferRegistrationWhenPackagesAreInUse);
  std::puts("PASS PackageManager5/9 and five AddPackageOptions round trips");

  if (name) {
    HSTRING_HEADER header;
    HSTRING id = nullptr;
    REQUIRE_OK(WindowsCreateStringReference(name, wcslen(name), &header, &id));
    ComPtr<IPackage> package;
    REQUIRE_OK(manager->FindPackageByUserSecurityIdPackageFullName(nullptr, id,
                                                                 &package));
    if (!package) return 4;
    ComPtr<IPackage4> sig;
    ComPtr<IPackage6> source;
    REQUIRE_OK(package.As(&sig));
    REQUIRE_OK(package.As(&source));
    PackageSignatureKind kind;
    REQUIRE_OK(sig->get_SignatureKind(&kind));
    if (kind < PackageSignatureKind_None || kind > PackageSignatureKind_System)
      return 5;
    ComPtr<IAppInstallerInfo> info;
    REQUIRE_OK(source->GetAppInstallerInfo(&info));
    if (info) {
      ComPtr<IUriRuntimeClass> uri;
      REQUIRE_OK(info->get_Uri(&uri));
      if (!uri) return 6;
    }
    std::printf("PASS IPackage4/6, signature %d, installer metadata %s\n",
                static_cast<int>(kind), info ? "present" : "absent");
  }

  int count = 0;
  auto handler = Callback<Handler>(
      [value = std::make_unique<int>(1), &count](DeploymentOperation* op,
                                                 AsyncStatus status) {
        if (op || status != AsyncStatus::Completed) return E_FAIL;
        count += *value;
        return S_OK;
      });
  ComPtr<IUnknown> identity;
  ComPtr<IAgileObject> agile;
  ComPtr<Handler> copy;
  REQUIRE_OK(handler.As(&identity));
  REQUIRE_OK(identity.As(&agile));
  REQUIRE_OK(agile.As(&copy));
  handler.Reset();
  identity.Reset();
  agile.Reset();
  REQUIRE_OK(copy->Invoke(nullptr, AsyncStatus::Completed));
  if (copy->Invoke(nullptr, AsyncStatus::Completed) != E_UNEXPECTED || count != 1)
    return 7;
  std::puts("PASS agile move-only callback, COM lifetime and single delivery");
  return 0;
}
}  // namespace

int wmain(int argc, wchar_t** argv) {
  REQUIRE_OK(RoInitialize(RO_INIT_MULTITHREADED));
  int status = Run(argc > 1 ? argv[1] : nullptr);
  RoUninitialize();
  return status;
}
