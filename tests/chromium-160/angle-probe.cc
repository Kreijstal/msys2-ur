// Link the actual ANGLE objects from a consumer and exercise its loader.
#include "common/vulkan/libvulkan_loader.h"
#include "common/vulkan/vulkan_icd.h"

#include <windows.h>

#include <cstdio>
#include <filesystem>

namespace fs = std::filesystem;

bool LoadedFrom(const fs::path& expected) {
  HMODULE handle = GetModuleHandleW(expected.filename().c_str());
  wchar_t file[32768];
  if (!handle || !GetModuleFileNameW(handle, file, std::size(file)))
    return false;
  std::printf("Loaded %ls\n", file);
  return fs::equivalent(file, expected);
}

int wmain(int argc, wchar_t** argv) {
  if (argc != 2)
    return 1;
  const fs::path prefix = argv[1];
  angle::vk::ScopedVkLoaderEnvironment environment(false, angle::vk::ICD::SwiftShader);
  wchar_t manifest[32768] = {};
  auto length = GetEnvironmentVariableW(L"VK_ICD_FILENAMES", manifest, std::size(manifest));
  if (!length || length >= std::size(manifest) || !fs::exists(manifest) ||
      !fs::equivalent(manifest, prefix / "share/vulkan/icd.d/vk_swiftshader_icd.json")) {
    std::fprintf(stderr, "Wrong SwiftShader manifest %ls\n", manifest);
    return 2;
  }
  auto loader = static_cast<HMODULE>(angle::vk::OpenLibVulkan());
  if (!loader || !LoadedFrom(prefix / "bin/vulkan-1.dll"))
    return 3;
  auto create = reinterpret_cast<PFN_vkCreateInstance>(GetProcAddress(loader, "vkCreateInstance"));
  auto destroy = reinterpret_cast<PFN_vkDestroyInstance>(GetProcAddress(loader, "vkDestroyInstance"));
  if (!create || !destroy)
    return 4;
  VkInstanceCreateInfo info{};
  info.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;
  VkInstance instance{};
  if (create(&info, nullptr, &instance) != VK_SUCCESS)
    return 5;
  bool shared = LoadedFrom(prefix / "bin/vk_swiftshader.dll");
  destroy(instance, nullptr);
  return shared ? 0 : 6;
}
