// Drive Chromium's XML and compression adapters through the product link.
#include <string>
#include <vector>

#include "third_party/libxml/chromium/xml_reader.h"
#include "third_party/libxml/chromium/xml_writer.h"
#include "third_party/zlib/google/compression_utils_portable.h"

#if !defined(USE_SYSTEM_ZLIB) || !USE_SYSTEM_ZLIB
#error "Chromium must select the installed zlib header"
#endif

extern "C" int check_xml_gzip() {
  const std::string text = "one < two & three > two";
  XmlWriter writer;
  writer.StartWriting();
  writer.StopIndenting();
  if (!writer.StartElement("root") || !writer.WriteElement("item", text) ||
      !writer.EndElement())
    return 1;
  writer.StopWriting();
  const std::string xml = writer.GetWrittenString();

  uLongf size = zlib_internal::GzipExpectedCompressedSize(xml.size());
  std::vector<Bytef> gzip(size);
  if (zlib_internal::GzipCompressHelper(
          gzip.data(), &size, reinterpret_cast<const Bytef*>(xml.data()),
          xml.size(), nullptr, nullptr) != Z_OK ||
      zlib_internal::GetGzipUncompressedSize(gzip.data(), size) != xml.size())
    return 2;

  uLongf length = xml.size();
  std::string restored(length, '\0');
  auto decompress = [&] {
    length = restored.size();
    return zlib_internal::GzipUncompressHelper(
        reinterpret_cast<Bytef*>(restored.data()), &length, gzip.data(), size);
  };
  if (decompress() != Z_OK || length != xml.size() || restored != xml)
    return 3;

  XmlReader reader;
  std::string content;
  if (!reader.Load(restored) || !reader.SkipToElement() ||
      reader.NodeName() != "root" || !reader.Read() ||
      reader.NodeName() != "item" || !reader.ReadElementContent(&content) ||
      content != text || !reader.IsClosingElement() ||
      reader.NodeName() != "root")
    return 4;

  // Corrupt the CRC in the gzip trailer, leaving the size intact.
  gzip[size - 8] ^= 1;
  return decompress() == Z_DATA_ERROR ? 0 : 5;
}
