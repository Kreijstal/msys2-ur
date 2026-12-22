// Launch this same executable through Chromium's Windows sandbox broker.
#include <windows.h>

#include <cstdio>
#include <memory>
#include <utility>

#include "base/at_exit.h"
#include "base/command_line.h"
#include "base/functional/bind.h"
#include "base/run_loop.h"
#include "base/task/single_thread_task_executor.h"
#include "base/task/thread_pool/thread_pool_instance.h"
#include "sandbox/policy/win/lpac_capability.h"
#include "sandbox/win/src/app_container.h"
#include "sandbox/win/src/sandbox.h"
#include "sandbox/win/src/sandbox_factory.h"

namespace {

class Delegate final : public sandbox::BrokerServicesDelegate {
 public:
  void OnCreateThreadActionCreateFailure(DWORD) override {}
  void OnCreateThreadActionDuplicateFailure(DWORD) override {}
};

int RunChild() {
  auto* target = sandbox::SandboxFactory::GetTargetServices();
  if (!target || target->Init() != sandbox::SBOX_ALL_OK)
    return 11;
  target->LowerToken();
  // The target's locked-down DACL can deny opening a new token handle.
  // Query its existing process token without asking for more access.
  const HANDLE token = GetCurrentProcessToken();
  if (!IsTokenRestricted(token))
    return 12;
  if (base::CommandLine::ForCurrentProcess()->HasSwitch("app-container")) {
    // The loader needs the UCRT64 bin directory. The broker must still
    // discard unrelated variables, including those starting with PATH.
    if (!GetEnvironmentVariableW(L"Path", nullptr, 0) ||
        GetEnvironmentVariableW(L"PATH_SANDBOX_TEST", nullptr, 0) ||
        GetLastError() != ERROR_ENVVAR_NOT_FOUND)
      return 18;
    DWORD container = 0;
    DWORD size = 0;
    PROCESS_MITIGATION_SYSTEM_CALL_DISABLE_POLICY mitigation{};
    if (!GetTokenInformation(token, TokenIsAppContainer, &container,
                             sizeof(container), &size) ||
        !container)
      return 16;
    if (!GetProcessMitigationPolicy(GetCurrentProcess(),
                                    ProcessSystemCallDisablePolicy, &mitigation,
                                    sizeof(mitigation)) ||
        !mitigation.DisallowWin32kSystemCalls)
      return 17;
  }
  alignas(TOKEN_MANDATORY_LABEL)
      BYTE buffer[sizeof(TOKEN_MANDATORY_LABEL) + SECURITY_MAX_SID_SIZE];
  DWORD length = 0;
  if (!GetTokenInformation(token, TokenIntegrityLevel, buffer, sizeof(buffer),
                           &length))
    return 13;
  PSID sid = reinterpret_cast<TOKEN_MANDATORY_LABEL*>(buffer)->Label.Sid;
  if (!IsValidSid(sid) || *GetSidSubAuthorityCount(sid) != 1 ||
      *GetSidSubAuthority(sid, 0) != SECURITY_MANDATORY_UNTRUSTED_RID)
    return 14;
  BOOL in_job = FALSE;
  if (!IsProcessInJob(GetCurrentProcess(), nullptr, &in_job) || !in_job)
    return 15;
  return 0;
}

int RunBroker(const base::FilePath& executable) {
  auto* broker = sandbox::SandboxFactory::GetBrokerServices();
  if (!broker ||
      broker->Init(std::make_unique<Delegate>()) != sandbox::SBOX_ALL_OK)
    return 21;
  auto policy = broker->CreatePolicy();
  auto* config = policy->GetConfig();
  if (config->SetJobLevel(sandbox::JobLevel::kLockdown, 0) !=
          sandbox::SBOX_ALL_OK ||
      config->SetTokenLevel(sandbox::USER_RESTRICTED_SAME_ACCESS,
                            sandbox::USER_LOCKDOWN) != sandbox::SBOX_ALL_OK ||
      config->SetIntegrityLevel(sandbox::INTEGRITY_LEVEL_LOW) !=
          sandbox::SBOX_ALL_OK)
    return 22;
  config->SetDelayedIntegrityLevel(sandbox::INTEGRITY_LEVEL_UNTRUSTED);
  config->SetLockdownDefaultDacl();
  base::CommandLine command(executable);
  command.AppendSwitch("sandbox-child");
  if (base::CommandLine::ForCurrentProcess()->HasSwitch("app-container")) {
    // Same test SID as Chromium's sandbox/win/src/app_container_test.cc.
    constexpr wchar_t sid[] =
        L"S-1-15-2-3251537155-1984446955-2931258699-841473695-1938553385-"
        L"924012148-2839372144";
    if (config->SetLowBox(sid) != sandbox::SBOX_ALL_OK)
      return 27;
    config->GetAppContainer()->AddImpersonationCapability(
        sandbox::policy::kLpacChromeInstallFiles);
    if (!SetEnvironmentVariableW(L"PATH_SANDBOX_TEST", L"broker-only"))
      return 29;
    config->SetFilterEnvironment(true);
    if (config->SetProcessMitigations(sandbox::MITIGATION_WIN32K_DISABLE) !=
            sandbox::SBOX_ALL_OK ||
        config->SetFakeGdiInit() != sandbox::SBOX_ALL_OK)
      return 28;
    command.AppendSwitch("app-container");
  }
  base::win::ScopedProcessInformation child;
  base::RunLoop loop;
  broker->SpawnTargetAsync(
      command, std::move(policy),
      base::BindOnce(
          [](base::win::ScopedProcessInformation* out, base::OnceClosure quit,
             base::win::ScopedProcessInformation process, DWORD error,
             sandbox::ResultCode result) {
            std::printf("SpawnTargetAsync result %d, Windows error %lu\n",
                        static_cast<int>(result), error);
            std::fflush(stdout);
            if (result == sandbox::SBOX_ALL_OK)
              *out = std::move(process);
            std::move(quit).Run();
          },
          &child, loop.QuitClosure()));
  loop.Run();
  if (!child.process_handle())
    return 23;
  if (ResumeThread(child.thread_handle()) != 1 ||
      WaitForSingleObject(child.process_handle(), 30000) != WAIT_OBJECT_0) {
    TerminateProcess(child.process_handle(), 24);
    return 24;
  }
  DWORD status = 0;
  if (!GetExitCodeProcess(child.process_handle(), &status))
    return 25;
  std::printf("Child status 0x%08lx\n", status);
  if (status != 0)
    return 26;
  if (command.HasSwitch("app-container"))
    std::puts("PASS AppContainer, environment filtering and Win32k lockdown");
  std::puts("PASS restricted token, untrusted integrity and job membership");
  return 0;
}

}  // namespace

int main(int argc, char** argv) {
  base::AtExitManager at_exit;
  base::CommandLine::Init(argc, argv);
  const auto* command = base::CommandLine::ForCurrentProcess();
  if (command->HasSwitch("sandbox-child"))
    return RunChild();
  base::SingleThreadTaskExecutor executor;
  base::ThreadPoolInstance::CreateAndStartWithDefaultParams("SandboxProbe");
  int result = RunBroker(command->GetProgram());
  base::ThreadPoolInstance::Get()->Shutdown();
  return result;
}
