/* Keep the media and color management libraries live for the parent process. */
#include <stdio.h>
#include <FLAC/format.h>
#include <aom/aom_codec.h>
#include <dav1d/dav1d.h>
#include <lcms2.h>
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <libavutil/avutil.h>
#include <opus/opus.h>

#ifdef CHECK_XML_GZIP
int check_xml_gzip(void);
#endif

int main(void) {
#ifdef CHECK_XML_GZIP
  int failure = check_xml_gzip();
  if (failure) {
    fprintf(stderr, "XML/gzip check failed at step %d\n", failure);
    return 1;
  }
#endif
  cmsHPROFILE profile = cmsCreate_sRGBProfile();
  if (!profile || cmsGetColorSpace(profile) != cmsSigRgbData ||
      !cmsCloseProfile(profile)) {
    return 1;
  }
  if (avcodec_version() >> 16 != LIBAVCODEC_VERSION_MAJOR ||
      avformat_version() >> 16 != LIBAVFORMAT_VERSION_MAJOR ||
      avutil_version() >> 16 != LIBAVUTIL_VERSION_MAJOR ||
      !FLAC__format_sample_rate_is_valid(48000) || !aom_codec_version() ||
      !dav1d_version() || !opus_get_version_string()) {
    return 1;
  }
  puts("ready");
  fflush(stdout);
  return getchar() == 'q' ? 0 : 1;
}
