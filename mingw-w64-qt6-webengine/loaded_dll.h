// Check the modules loaded by the current process without loading new ones.
#pragma once

#include <windows.h>

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>

#include "base/check.h"

inline void CheckLoadedDll(const wchar_t* name) {
  const wchar_t* directory = _wgetenv(L"QT_PROBE_DLL_DIR");
  CHECK(directory && *directory);
  const HMODULE module = GetModuleHandleW(name);
  CHECK(module);
  std::wstring path(32768, L'\0');
  const DWORD length = GetModuleFileNameW(module, path.data(), path.size());
  CHECK(length > 0 && length < path.size());
  path.resize(length);
  std::printf("Loaded %ls\n", path.c_str());
  std::fflush(stdout);
  CHECK(std::filesystem::equivalent(path, std::filesystem::path(directory) / name));
}
