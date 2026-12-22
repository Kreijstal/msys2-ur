"""Exercise each product's FFmpeg allowlist and libFLAC sound handler on UCRT64."""

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

import check_objects

COMMON = "obj/media/ffmpeg/ffmpeg/ffmpeg_common.o"
GLUE = "obj/media/filters/filters/ffmpeg_glue.o"
OBJECTS = [
    COMMON,
    GLUE,
    "obj/media/filters/filters/in_memory_url_protocol.o",
    "obj/media/audio/audio/flac_audio_handler.o",
    "obj/media/base/base/audio_bus.o",
    "obj/media/base/base/audio_fifo.o",
    "obj/media/base/base/audio_timestamp_helper.o",
    "obj/media/base/base/container_names.o",
    "obj/media/base/base/bit_reader.o",
]


def fixtures(stage):
    def ffmpeg(*args):
        subprocess.run(
            ["ffmpeg", "-v", "error", "-nostdin", *args],
            cwd=stage,
            check=True,
            timeout=60,
        )

    for encoder, name in (
        ("libmp3lame", "sample.mp3"),
        ("libopus", "sample.opus"),
        ("flac", "sample.flac"),
        ("aac", "sample.aac"),
        ("alac", "blocked.m4a"),
    ):
        ffmpeg(
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=0.25",
            "-ac",
            "1",
            "-c:a",
            encoder,
            name,
        )
    ffmpeg(
        "-i",
        "sample.mp3",
        "-i",
        "sample.flac",
        "-map",
        "0:a",
        "-map",
        "1:a",
        "-c:a",
        "copy",
        "mixed.mka",
    )


def check(out, stage, libs):
    commands = check_objects.compile_rules(out, OBJECTS)
    source = Path(__file__).with_name("audio-probe.cc").resolve()
    probe = commands[GLUE].rpartition(" -c ")[0] + f' -c "{source}"'
    commands["probe.o"] = probe
    check_objects.prepare(out, commands)
    objects = []
    for path, command in commands.items():
        # Drop unrelated video, vector math and device setup functions.
        if path == COMMON or path.endswith("/audio_bus.o"):
            command += " -flto -fno-fat-lto-objects"
        obj = stage / Path(path).name
        subprocess.run(command + f' -o "{obj}"', cwd=out, check=True)
        objects.append(obj)
    subprocess.run(
        [
            "g++",
            "-O2",
            "-fno-exceptions",
            "-fno-rtti",
            "-flto",
            "-fuse-linker-plugin",
            *objects,
            f"-L{libs}",
            f"-L{libs.parent / 'v8-c160'}",
            "-lv8_libperfetto-c160",
            "-lbase-c160",
            "-lthird_party_abseil-cpp_absl-c160",
            "-lbase_allocator_partition_allocator_src_partition_alloc_allocator_core-c160",
            "-lavformat",
            "-lavcodec",
            "-lavutil",
            "-lFLAC",
            "-o",
            "audio.exe",
        ],
        cwd=stage,
        check=True,
    )
    subprocess.run([stage / "audio.exe"], cwd=stage, check=True, timeout=60)
    print(f"PASS system FFmpeg audio for {out}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "outputs", type=Path, nargs="+", help="prepared GN output directories"
    )
    args = parser.parse_args()
    if os.environ.get("MSYSTEM") != "UCRT64":
        parser.error("run in a UCRT64 shell")
    prefix = subprocess.check_output(
        ["cygpath", "-am", os.environ["MINGW_PREFIX"]], text=True
    ).strip()
    libs = Path(prefix) / "lib/chromium-c160"
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp).resolve()
        fixtures(stage)
        for out in args.outputs:
            check(out.resolve(), stage, libs)


if __name__ == "__main__":
    main()
