// Give Chromium sandbox targets access to their own installed runtime.
// See chrome/installer/setup/configure_app_container_sandbox.cc at
// 160.0.8195.45.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <aclapi.h>
#include <sddl.h>
#include <windows.h>

#include <cstdio>
#include <cstring>
#include <filesystem>
#include <memory>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
namespace fs = std::filesystem;
using Handle = std::unique_ptr<void, decltype(&CloseHandle)>;
using Local = std::unique_ptr<void, decltype(&LocalFree)>;

constexpr const wchar_t* capabilities[] = {
    L"S-1-15-3-1024-3424233489-972189580-2057154623-747635277-1604371224-"
    L"316187997-3786583170-1043257646",
    L"S-1-15-3-1024-2302894289-466761758-1166120688-1039016420-2430351297-"
    L"4240214049-4028510897-3317428798"};

[[noreturn]] void fail(const char* operation, DWORD error = GetLastError()) {
  throw std::system_error(error, std::system_category(), operation);
}

void check(DWORD error, const char* operation) {
  if (error != ERROR_SUCCESS)
    fail(operation, error);
}

Local capability(const wchar_t* value) {
  PSID sid;
  if (!ConvertStringSidToSidW(value, &sid))
    fail("ConvertStringSidToSid");
  return Local(sid, LocalFree);
}

bool grant(HANDLE file, DWORD mask) {
  static const Local sids[] = {capability(capabilities[0]),
                               capability(capabilities[1])};
  PACL acl = nullptr;
  PSECURITY_DESCRIPTOR sd = nullptr;
  check(GetSecurityInfo(file, SE_FILE_OBJECT, DACL_SECURITY_INFORMATION,
                        nullptr, nullptr, &acl, nullptr, &sd),
        "GetSecurityInfo");
  Local descriptor(sd, LocalFree);
  if (!acl || !IsValidAcl(acl))
    throw std::runtime_error("Missing or invalid DACL");
  EXPLICIT_ACCESSW changes[2] = {};
  DWORD count = 0;
  for (const auto& sid : sids) {
    bool found = false;
    for (DWORD i = 0; i < acl->AceCount; ++i) {
      void* entry;
      if (!GetAce(acl, i, &entry))
        fail("GetAce");
      auto* ace = static_cast<ACCESS_ALLOWED_ACE*>(entry);
      if (ace->Header.AceType == ACCESS_ALLOWED_ACE_TYPE &&
          !(ace->Header.AceFlags & INHERIT_ONLY_ACE) &&
          (ace->Mask & mask) == mask && EqualSid(&ace->SidStart, sid.get())) {
        found = true;
        break;
      }
    }
    if (found)
      continue;
    auto& change = changes[count++];
    change.grfAccessPermissions = mask;
    change.grfAccessMode = GRANT_ACCESS;
    BuildTrusteeWithSidW(&change.Trustee, sid.get());
  }
  if (!count)
    return false;
  PACL next = nullptr;
  check(SetEntriesInAclW(count, changes, acl, &next), "SetEntriesInAcl");
  Local new_acl(next, LocalFree);
  check(SetSecurityInfo(file, SE_FILE_OBJECT, DACL_SECURITY_INFORMATION,
                        nullptr, nullptr, next, nullptr),
        "SetSecurityInfo");
  return true;
}

std::wstring final_path(HANDLE h) {
  std::wstring name(32768, L'\0');
  auto n = GetFinalPathNameByHandleW(h, name.data(), name.size(), 0);
  if (!n || n >= name.size())
    fail("GetFinalPathNameByHandle");
  name.resize(n);
  return name;
}

// Inspect imports without running the image or any DLL entry points.
class Image {
  Handle mapping{nullptr, CloseHandle};
  std::unique_ptr<const void, decltype(&UnmapViewOfFile)> view{nullptr,
                                                               UnmapViewOfFile};

  const char* checked(DWORD rva, size_t size) const {
    const auto* p = static_cast<const char*>(view.get()) + rva;
    MEMORY_BASIC_INFORMATION info{};
    if (!VirtualQuery(p, &info, sizeof(info)) ||
        info.AllocationBase != view.get() || info.State != MEM_COMMIT ||
        (info.Protect & (PAGE_NOACCESS | PAGE_GUARD)) ||
        size >
            info.RegionSize - (p - static_cast<const char*>(info.BaseAddress)))
      throw std::runtime_error("Invalid PE data");
    return p;
  }

  template <typename T>
  T read(DWORD rva) const {
    T value;
    std::memcpy(&value, checked(rva, sizeof(T)), sizeof(T));
    return value;
  }

 public:
  explicit Image(HANDLE file) {
    mapping.reset(CreateFileMappingW(
        file, nullptr, PAGE_READONLY | SEC_IMAGE_NO_EXECUTE, 0, 0, nullptr));
    if (!mapping)
      fail("CreateFileMapping");
    view.reset(MapViewOfFile(mapping.get(), FILE_MAP_READ, 0, 0, 0));
    if (!view)
      fail("MapViewOfFile");
  }

  std::vector<std::string> imports() const {
    auto head = read<IMAGE_NT_HEADERS64>(read<IMAGE_DOS_HEADER>(0).e_lfanew);
    if (head.Signature != IMAGE_NT_SIGNATURE ||
        head.OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC)
      throw std::runtime_error("Expected a 64-bit PE image");
    std::vector<std::string> result;
    for (int kind :
         {IMAGE_DIRECTORY_ENTRY_IMPORT, IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT}) {
      auto dir = head.OptionalHeader.DataDirectory[kind];
      if (!dir.VirtualAddress)
        continue;
      const DWORD stride = kind == IMAGE_DIRECTORY_ENTRY_IMPORT
                               ? sizeof(IMAGE_IMPORT_DESCRIPTOR)
                               : sizeof(IMAGE_DELAYLOAD_DESCRIPTOR);
      for (uint64_t offset = 0; offset + stride <= dir.Size; offset += stride) {
        uint64_t pos = dir.VirtualAddress + offset;
        if (pos > MAXDWORD)
          throw std::runtime_error("Invalid PE directory");
        DWORD name = kind == IMAGE_DIRECTORY_ENTRY_IMPORT
                         ? read<IMAGE_IMPORT_DESCRIPTOR>(pos).Name
                         : read<IMAGE_DELAYLOAD_DESCRIPTOR>(pos).DllNameRVA;
        if (!name)
          break;
        std::string dll;
        for (size_t n = 0; n < MAX_PATH && n <= MAXDWORD - name; ++n) {
          char ch = *checked(name + n, 1);
          if (!ch)
            break;
          dll.push_back(ch);
        }
        if (dll.empty() || dll.size() == MAX_PATH ||
            dll.find_first_of("\\/:") != std::string::npos)
          throw std::runtime_error("Invalid PE import name");
        result.push_back(dll);
      }
    }
    return result;
  }
};

struct Less {
  bool operator()(const fs::path& a, const fs::path& b) const {
    return _wcsicmp(a.c_str(), b.c_str()) < 0;
  }
};

class Runtime {
  fs::path root;
  fs::path bin;
  fs::path stage_from;
  std::wstring prefix;
  std::set<fs::path, Less> visited;
  std::vector<fs::path> targets;
  fs::path current;

  Handle open(const fs::path& path, DWORD rights) {
    current = path;
    HANDLE h = CreateFileW(
        path.c_str(), rights, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
        OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, nullptr);
    if (h == INVALID_HANDLE_VALUE)
      fail("CreateFile");
    Handle file(h, CloseHandle);
    BY_HANDLE_FILE_INFORMATION info{};
    if (!GetFileInformationByHandle(h, &info))
      fail("GetFileInformationByHandle");
    if (info.dwFileAttributes &
            (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DIRECTORY) ||
        info.nNumberOfLinks != 1 || !final_path(h).starts_with(prefix))
      throw std::runtime_error("Expected a regular file owned by this prefix");
    return file;
  }

  void add(const fs::path& file) {
    if (visited.insert(file).second)
      targets.push_back(file);
  }

  void optional(const fs::path& path) {
    if (fs::exists(path))
      add(path);
  }

  void packs(const fs::path& dir, const wchar_t* start = L"") {
    if (!fs::exists(dir))
      return;
    for (const auto& entry : fs::directory_iterator(dir)) {
      const auto& file = entry.path();
      if (file.extension() == ".pak" &&
          file.filename().native().starts_with(start))
        add(file);
    }
  }

  void library(const fs::path& name) {
    auto path = bin / name;
    if (!stage_from.empty() && !fs::exists(path) &&
        fs::is_regular_file(stage_from / name)) {
      fs::copy_file(stage_from / name, path);
    }
    optional(path);
  }

 public:
  Runtime(fs::path path, fs::path source)
      : root(std::move(path)),
        bin(root / "bin"),
        stage_from(std::move(source)) {
    HANDLE h = CreateFileW(root.c_str(), FILE_READ_ATTRIBUTES,
                           FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
                           OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    if (h == INVALID_HANDLE_VALUE)
      fail("Open prefix");
    Handle dir(h, CloseHandle);
    prefix = final_path(h) + L"\\";
    if (!stage_from.empty()) {
      if (!fs::create_directory(bin))
        throw std::runtime_error("Staging requires a fresh bin directory");
    }
  }

  void run(const std::wstring& product) try {
    auto app = root / "lib" / product;
    if (product == L"chromium" || product == L"electron") {
      add(app / (product == L"chromium" ? "chrome.exe" : "electron.exe"));
      if (product == L"chromium") {
        add(app / "chrome.dll");
        optional(app / "chrome_renderer.dll");
      } else {
        optional(app / "resources/default_app.asar");
      }
      packs(app);
      packs(app / "locales");
    } else if (product == L"qt6-webengine") {
      app = bin;
      add(bin / "QtWebEngineProcess.exe");
      add(bin / "Qt6WebEngineCore.dll");
      packs(root / "share/qt6/resources", L"qtwebengine_");
      packs(root / "share/qt6/translations/qtwebengine_locales");
    } else if (product == L"sandbox-probe") {
      add(app / "sandbox_probe.exe");
    } else {
      throw std::runtime_error("Unknown application");
    }

    // Resolve only the executable directory and the selected prefix's bin.
    // Neither PATH nor the current working directory participates.
    for (size_t i = 0; i < targets.size(); ++i) {
      const auto path = targets[i];
      auto file = open(path, GENERIC_READ);
      if (!executable(path))
        continue;
      for (const auto& name : Image(file.get()).imports()) {
        if (_wcsicmp(fs::path(name).extension().c_str(), L".dll"))
          continue;
        if (app != bin && fs::is_regular_file(app / name))
          add(app / name);
        else
          library(name);
      }
    }

    size_t changed = 0;
    for (const auto& path : targets) {
      auto file = open(path, READ_CONTROL | WRITE_DAC);
      DWORD mask = FILE_GENERIC_READ;
      if (executable(path))
        mask |= FILE_GENERIC_EXECUTE;
      changed += grant(file.get(), mask);
    }
    std::printf("Checked %zu runtime files, updated %zu\n", targets.size(),
                changed);
  } catch (...) {
    std::fwprintf(stderr, L"%ls\n", current.c_str());
    throw;
  }

  static bool executable(const fs::path& path) {
    auto ext = path.extension();
    return !_wcsicmp(ext.c_str(), L".exe") || !_wcsicmp(ext.c_str(), L".dll");
  }
};
}  // namespace

int wmain(int argc, wchar_t** argv) {
  if (argc != 2 && argc != 3 &&
      (argc != 5 || std::wstring_view(argv[3]) != L"--stage-from")) {
    std::fputs("Usage: sandbox-access [PREFIX] PRODUCT [--stage-from BIN]\n",
               stderr);
    return 2;
  }
  try {
    if (argc == 2) {
      // The hook can run outside an MSYS2 shell or under a different root.
      std::wstring name(32768, L'\0');
      DWORD length = GetModuleFileNameW(nullptr, name.data(), name.size());
      if (!length || length >= name.size())
        fail("GetModuleFileName");
      name.resize(length);
      fs::path executable(name);
      auto root =
          executable.parent_path().parent_path().parent_path().parent_path();
      if (executable !=
          root / "share/chromium-base-c160/bin/sandbox-access.exe")
        throw std::runtime_error("Unexpected SDK installation path");
      Runtime(root, {}).run(argv[1]);
      return 0;
    }
    Runtime(argv[1], argc == 5 ? argv[4] : L"").run(argv[2]);
    return 0;
  } catch (const std::exception& e) {
    std::fwprintf(stderr, L"Sandbox access setup failed: %hs\n", e.what());
    return 1;
  }
}
