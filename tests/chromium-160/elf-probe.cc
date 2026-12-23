// Verify the early-loading DLL in either a minimal host or the real launcher.
#include <windows.h>

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>

#include "chrome/chrome_elf/chrome_elf_main.h"
#include "components/startup_metric_utils/common/preread_experiment_group.h"

namespace fs = std::filesystem;

bool LoadedFrom(const wchar_t* name, const fs::path& directory) {
  const HMODULE module = GetModuleHandleW(name);
  if (!module)
    return false;
  std::wstring path(32768, L'\0');
  const DWORD length = GetModuleFileNameW(module, path.data(), path.size());
  if (!length || length == path.size())
    return false;
  path.resize(length);
  std::printf("Loaded %ls\n", path.c_str());
  return fs::equivalent(path, directory / name);
}

int CheckStartup(bool browser) {
  const wchar_t* bin = _wgetenv(L"C160_BIN");
  if (!bin ||
      !LoadedFrom(L"chrome_elf.dll", fs::current_path()) ||
      !LoadedFrom(L"base-c160.dll", bin) ||
      !LoadedFrom(L"third_party_abseil-cpp_absl-c160.dll", bin) ||
      !LoadedFrom(L"base_allocator_partition_allocator_src_partition_alloc_allocator_core-c160.dll", bin))
    return 1;
  if (!browser)
    return 0;
  std::wstring profile(32768, L'\0');
  std::wstring invalid(32768, L'\0');
  bool policy = false;
  if (!GetUserDataDirectoryThunk(profile.data(), profile.size(), invalid.data(),
                                 invalid.size(), &policy) ||
      policy || invalid.front() || IsTemporaryUserDataDirectoryCreatedForHeadless() ||
      !fs::equivalent(profile.c_str(), fs::current_path() / "profile"))
    return 2;
  std::puts("PASS chrome_elf browser process, profile and shared DLLs");
  return 0;
}

#if defined(PROBE_ENTRY)
namespace sandbox {
struct SandboxInterfaceInfo;
}

// Match the DLL_MAIN signature in chrome/app/main_dll_loader_win.cc.
// Each fixture exports only the entry point expected for its own DLL.
extern "C" __declspec(dllexport) int __cdecl PROBE_ENTRY(
    HINSTANCE instance, sandbox::SandboxInterfaceInfo* sandbox_info,
    int64_t, int64_t begin, int64_t end,
    startup_metric_utils::PrereadExperimentGroup group) {
  if (!sandbox_info || instance != GetModuleHandleW(nullptr) || end < begin)
    return 4;
  const bool browser = IsBrowserProcess();
  if (!browser && group != startup_metric_utils::PrereadExperimentGroup::kUnknown)
    return 5;
  if (int result = CheckStartup(browser))
    return result;
  // The launcher imports four additional DLLs beyond chrome_elf's own set.
  const wchar_t* bin = _wgetenv(L"C160_BIN");
  if (!LoadedFrom(L"crcrypto-c160.dll", bin) ||
      !LoadedFrom(L"mojo_public_cpp_bindings_bindings_base-c160.dll", bin) ||
      !LoadedFrom(L"third_party_protobuf_protobuf_full_and_lite_library-c160.dll", bin) ||
      !LoadedFrom(L"libv8_libperfetto-c160.dll", bin))
    return 6;
  return PROBE_CODE + (browser ? 0 : 1);
}
#else
int main() {
  return IsBrowserProcess() ? CheckStartup(true) : 3;
}
#endif
