// Exercise the system FFmpeg decoders and Chromium's libFLAC sound handler.
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include "media/audio/flac_audio_handler.h"
#include "media/base/audio_bus.h"
#include "media/ffmpeg/ffmpeg_common.h"
#include "media/filters/in_memory_url_protocol.h"

static bool Decode(AVFormatContext* format, const AVCodec* decoder) {
  if (avformat_find_stream_info(format, nullptr) < 0)
    return false;
  auto* context = avcodec_alloc_context3(decoder);
  auto* packet = av_packet_alloc();
  auto* frame = av_frame_alloc();
  bool decoded = false;
  if (context && packet && frame &&
      avcodec_parameters_to_context(context, format->streams[0]->codecpar) >=
          0) {
    context->codec_whitelist = av_strdup(media::GetAllowedAudioDecoders());
    if (context->codec_whitelist &&
        avcodec_open2(context, decoder, nullptr) >= 0) {
      while (av_read_frame(format, packet) == 0) {
        const int sent = avcodec_send_packet(context, packet);
        av_packet_unref(packet);
        if (sent < 0)
          break;
        const int received = avcodec_receive_frame(context, frame);
        if (received == AVERROR(EAGAIN))
          continue;
        decoded = received >= 0 && frame->nb_samples > 0 &&
                  frame->sample_rate == 48000 &&
                  frame->ch_layout.nb_channels == 1;
        break;
      }
    }
  }
  av_frame_free(&frame);
  av_packet_free(&packet);
  avcodec_free_context(&context);
  return decoded;
}

static bool Check(const char* file, AVCodecID id, const char* expected) {
  std::ifstream input(file, std::ios::binary);
  std::vector<uint8_t> data(std::istreambuf_iterator<char>{input}, {});
  if (data.empty())
    return false;
  media::InMemoryUrlProtocol protocol(data, false);
  media::FFmpegGlue glue(&protocol);
  if (!glue.OpenContext())
    return false;
  AVFormatContext* format = glue.format_context();
  if (!format->codec_whitelist ||
      std::strcmp(format->codec_whitelist, media::GetAllowedAudioDecoders()))
    return false;
  const AVCodec* selected = format->audio_codec;
  if (id == AV_CODEC_ID_NONE) {
    const bool mixed =
        format->nb_streams == 2 && !selected &&
        format->streams[0]->codecpar->codec_id == AV_CODEC_ID_MP3 &&
        format->streams[1]->codecpar->codec_id == AV_CODEC_ID_FLAC;
    std::printf("%s %s no format-wide override\n", mixed ? "PASS" : "FAIL",
                file);
    return mixed;
  }
  if (format->nb_streams != 1 || format->streams[0]->codecpar->codec_id != id)
    return false;
  const AVCodec* decoder = media::FindAllowedAudioDecoder(id);
  const bool ok = expected ? decoder && selected == decoder &&
                                 !std::strcmp(decoder->name, expected) &&
                                 Decode(format, decoder)
                           : avcodec_find_decoder(id) && !decoder && !selected;
  std::printf("%s %s %s\n", ok ? "PASS" : "FAIL", file,
              expected ? expected : "denied");
  return ok;
}

static bool CheckFlacSound() {
  std::ifstream input("sample.flac", std::ios::binary);
  std::string bytes(std::istreambuf_iterator<char>{input}, {});
  if (bytes.empty())
    return false;
  media::FlacAudioHandler sound(bytes);
  if (!sound.Initialize() || sound.GetNumChannels() != 1 ||
      sound.GetSampleRate() != 48000 ||
      sound.GetDuration().InMilliseconds() != 250)
    return false;
  auto bus = media::AudioBus::Create(1, 1024);
  size_t frames = 0;
  if (!sound.CopyTo(bus.get(), &frames) || frames != 1024)
    return false;
  const auto samples = bus->channel(0);
  const auto [low, high] = std::minmax_element(samples.begin(), samples.end());
  if (!(*low < -0.12f && *high > 0.12f))
    return false;
  std::printf("PASS Chromium libFLAC handler %zu frames, %.3f to %.3f\n",
              frames, *low, *high);
  return true;
}

int main() {
  av_log_set_level(AV_LOG_ERROR);
  if (media::FindAllowedAudioDecoder(AV_CODEC_ID_NONE) ||
      media::FindAllowedAudioDecoder(AV_CODEC_ID_H264))
    return 1;
  bool ok = Check("sample.mp3", AV_CODEC_ID_MP3, "mp3");
  ok &= Check("sample.opus", AV_CODEC_ID_OPUS, "libopus");
  ok &= Check("sample.flac", AV_CODEC_ID_FLAC, "flac");
  ok &= Check("sample.aac", AV_CODEC_ID_AAC, "aac");
  ok &= Check("blocked.m4a", AV_CODEC_ID_ALAC, nullptr);
  ok &= Check("mixed.mka", AV_CODEC_ID_NONE, nullptr);
  ok &= CheckFlacSound();
  return ok ? 0 : 1;
}
