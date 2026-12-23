// Exercise the PDFium code used to convert embedded ICC profiles to sRGB.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>

#include "core/fxcodec/icc/icc_transform.h"

#ifndef USE_SYSTEM_LCMS2
#error "PDFium must select the installed Little CMS header"
#endif

int main() {
  using fxcodec::IccTransform;
  const uint8_t invalid[] = {7, 42, 0, 0};
  if (IccTransform::CreateTransformSRGB(invalid))
    return 1;

  cmsHPROFILE profile = cmsCreate_sRGBProfile();
  if (!profile)
    return 2;
  cmsUInt32Number size = 0;
  if (!cmsSaveProfileToMem(profile, nullptr, &size) || !size) {
    cmsCloseProfile(profile);
    return 3;
  }
  std::vector<uint8_t> bytes(size);
  const bool saved = cmsSaveProfileToMem(profile, bytes.data(), &size);
  if (!cmsCloseProfile(profile) || !saved)
    return 4;

  auto transform = IccTransform::CreateTransformSRGB(bytes);
  if (!transform || transform->components() != 3 || !transform->IsNormal())
    return 5;
  const float rgb[] = {0.25f, 0.75f, 1.0f};
  float converted[3] = {};
  transform->Translate(rgb, converted);
  for (int i = 0; i < 3; ++i) {
    if (!std::isfinite(converted[i]) || std::abs(converted[i] - rgb[i]) > 0.01f)
      return 6;
  }

  // PDFium writes BGR scanlines. Check the channel order across two pixels.
  constexpr std::array<uint8_t, 6> pixels{15, 80, 190, 245, 100, 25};
  constexpr std::array<uint8_t, 6> bgr{190, 80, 15, 25, 100, 245};
  std::array<uint8_t, 6> line{};
  transform->TranslateScanline(line, pixels, 2);
  const auto close = [](int a, int b) { return std::abs(a - b) <= 1; };
  return std::equal(line.begin(), line.end(), bgr.begin(), close) ? 0 : 7;
}
