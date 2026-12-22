// Verify the browser's early-loading DLL and its shared SDK imports.
#include <windows.h>

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>

#include "chrome/chrome_elf/chrome_elf_main.h"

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

int main() {
  const wchar_t* bin = _wgetenv(L"C160_BIN");
  if (!bin || !IsBrowserProcess() ||
      !LoadedFrom(L"chrome_elf.dll", fs::current_path()) ||
      !LoadedFrom(L"base-c160.dll", bin) ||
      !LoadedFrom(L"third_party_abseil-cpp_absl-c160.dll", bin) ||
      !LoadedFrom(L"base_allocator_partition_allocator_src_partition_alloc_allocator_core-c160.dll", bin))
    return 1;
  std::wstring profile(32768, L'\0');
  std::wstring invalid(32768, L'\0');
  bool policy = false;
  if (!GetUserDataDirectoryThunk(profile.data(), profile.size(), invalid.data(),
                                 invalid.size(), &policy) ||
      policy || invalid.front() || IsTemporaryUserDataDirectoryCreatedForHeadless() ||
      !fs::equivalent(profile.c_str(), fs::current_path() / "profile"))
    return 2;
  std::puts("PASS chrome_elf browser process, profile and shared DLLs");
}
