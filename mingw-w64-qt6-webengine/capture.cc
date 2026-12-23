// Exercise the Qt window policy on a real HWND without capturing any pixels.
#include "chrome/browser/media/webrtc/desktop_capture_devices_util.h"

#include <windows.h>

#include <cstdio>
#include <initializer_list>

int main() {
  using Id = content::DesktopMediaID;
  HWND window = CreateWindowExW(0, L"STATIC", L"Qt capture policy probe",
                                WS_OVERLAPPEDWINDOW, 0, 0, 48, 48, nullptr,
                                nullptr, GetModuleHandleW(nullptr), nullptr);
  if (!window) {
    std::fprintf(stderr, "CreateWindowExW failed (%lu)\n", GetLastError());
    return 1;
  }
  Id id(Id::TYPE_WINDOW, reinterpret_cast<Id::Id>(window));
  for (DWORD flag : {WDA_NONE, WDA_MONITOR, WDA_EXCLUDEFROMCAPTURE, WDA_NONE}) {
    if (!SetWindowDisplayAffinity(window, flag)) {
      std::fprintf(stderr, "SetWindowDisplayAffinity(%lu) failed (%lu)\n",
                   flag, GetLastError());
      return 2;
    }
    if (IsWindowSharingBlockedByDataProtection(id) != (flag != WDA_NONE)) {
      std::fprintf(stderr, "Wrong policy for window affinity %lu\n", flag);
      return 3;
    }
  }
  if (!DestroyWindow(window) || !IsWindowSharingBlockedByDataProtection(id) ||
      !IsWindowSharingBlockedByDataProtection(Id(Id::TYPE_WINDOW, Id::kNullId))) {
    std::fputs("A destroyed or null window was accepted\n", stderr);
    return 4;
  }
  id.id_type = Id::IdType::kNativePickerSession;
  if (IsWindowSharingBlockedByDataProtection(id) ||
      IsWindowSharingBlockedByDataProtection(Id(Id::TYPE_SCREEN, id.id))) {
    std::fputs("A picker session or screen was treated as an HWND\n", stderr);
    return 5;
  }
  std::puts("PASS Qt window capture policy (8 cases)");
}
