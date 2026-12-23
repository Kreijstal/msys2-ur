"""Exercise Chromium adapters and verify DLL resolution on all four UCRT64 links."""

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import Timer

import check_graph
import check_objects

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "v8-chromium"))
import check_modules

XML_GZIP_DLLS = ("libxml2", "zlib1")


def compile_probe(out, stage, paths, source, *, generate=False):
    """Compile the probe with the first object's defines and include paths."""
    commands = check_objects.compile_rules(out, paths)
    flags = commands[paths[0]].rpartition(" -c ")[0]
    commands[source.stem + ".o"] = f'{flags} -c "{source}"'
    if generate:
        check_objects.prepare(out, commands)
    objects = []
    for path, command in commands.items():
        obj = stage / Path(path).name
        subprocess.run(command + f' -o "{obj}"', cwd=out, check=True)
        objects.append(obj)
    return objects


def build_xml_gzip(out, stage):
    """Compile the adapters with the defines and include paths of each product."""
    root = "obj/third_party"
    gzip = f"{root}/zlib/google/compression_utils_portable/compression_utils_portable.o"
    paths = [gzip] + [
        f"{root}/libxml/{name}/{name}.o"
        for name in ("libxml_utils", "xml_reader", "xml_writer")
    ]
    return compile_probe(out, stage, paths, HERE / "xml-gzip-probe.cc")


def qt_response(out, stage, libraries):
    # CMake passes the exported arguments straight to g++. Running them
    # through gcc_link_wrapper.py would hide invalid -lfoo.lib flags.
    response = out / "QtWebEngineCore_libs.rsp"
    lines = response.read_text(encoding="utf-8").splitlines()
    copied = out.parents[3] / "CMakeFiles_QtWebEngineCore_Release_libs.rsp"
    if copied.exists() and copied.read_text(encoding="utf-8").splitlines() != lines:
        raise ValueError(f"Stale Qt link response {copied}")
    expected = [
        lib.removesuffix(".lib") if lib.startswith("-l") else (out / lib).as_posix()
        for lib in libraries
    ]
    # The export appends GN's local Rust crates after the external libs.
    # Those crates are built later. Keep the original quoting and ordering.
    selected = lines[: len(libraries)]
    if selected != [f'"{lib}"' for lib in expected]:
        raise ValueError(f"Qt link response disagrees with GN libraries in {response}")
    probe = stage / response.name
    probe.write_text("\n".join(selected) + "\n", encoding="utf-8")
    return "@" + str(probe)


def build(out, target, stage, installed, adapters=()):
    rule = (out / "obj" / check_graph.LINKS[target]).read_text()
    check_graph.check_link(rule, installed)
    libraries = check_graph.link_libraries(rule)
    exe = stage / f"{target}.exe"
    driver = []
    if target == "QtWebEngineCore":
        args = [qt_response(out, stage, libraries)]
    else:
        with (out / "toolchain.ninja").open() as stream:
            command = next(line for line in stream if '/gcc_link_wrapper.py"' in line)
        wrapper = re.search(r'"([^"]+/gcc_link_wrapper\.py)"', command)[1]
        driver = [sys.executable, "-B", wrapper, "--output", exe, "--"]
        args = libraries
    subprocess.run(
        [
            *driver,
            "g++",
            *(["-DCHECK_XML_GZIP"] if adapters else []),
            "-x",
            "c",
            HERE / "media-imports.c",
            "-x",
            "none",
            *adapters,
            "-o",
            exe,
            "-Wl,--start-group",
            *args,
            "-Wl,--end-group",
        ],
        cwd=out,
        check=True,
        timeout=120,
    )
    return exe, len(libraries)


def audit(exe, system_bin, extra=()):
    env = os.environ.copy()
    env["PATH"] = str(system_bin) + os.pathsep + env["PATH"]
    with subprocess.Popen(
        [exe],
        cwd=exe.parent,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as process:
        timeout = Timer(30, process.kill)
        timeout.start()
        try:
            if process.stdout.readline().strip() != b"ready":
                raise RuntimeError(
                    f"{exe.name} could not initialize its media libraries"
                )
            modules = check_modules.loaded_modules(process.pid)
            check_modules.verify_media(exe.stem, modules, system_bin)
            if extra:
                check_modules.verify_libraries(exe.stem, modules, system_bin, extra)
            process.stdin.write(b"q")
            process.stdin.flush()
            if process.wait(timeout=10):
                raise RuntimeError(f"{exe.name} failed at exit")
        finally:
            timeout.cancel()
            if process.poll() is None:
                process.kill()


def check_icc(out, stage, prefix):
    """Run PDFium's real color conversion with the product's GN flags."""
    check_graph.check_pdfium(out)
    root = "obj/third_party/pdfium/core"
    transform = f"{root}/fxcodec/fxcodec/icc_transform.o"
    paths = [transform] + [
        f"{root}/fxcrt/fxcrt/{name}.o"
        for name in ("fx_memory", "fx_memory_pa", "alias")
    ]
    objects = compile_probe(out, stage, paths, HERE / "icc-probe.cc", generate=True)
    allocator = (
        "base_allocator_partition_allocator_src_partition_alloc_allocator_core-c160"
    )
    exe = stage / "icc.exe"
    subprocess.run(
        [
            "g++",
            *objects,
            f"-L{prefix / 'lib/chromium-c160'}",
            f"-l{allocator}",
            "-llcms2",
            "-o",
            exe,
        ],
        cwd=stage,
        check=True,
    )
    imports = subprocess.check_output(["objdump", "-p", exe], text=True)
    dlls = re.findall(r"dll name: (\S+)", imports.lower())
    if f"{allocator}.dll" not in dlls or not any(
        re.fullmatch(r"liblcms2(-[0-9]+)?\.dll", dll) for dll in dlls
    ):
        raise ValueError(f"Missing PDFium shared libraries in {dlls}")
    env = os.environ.copy()
    env["PATH"] = str(prefix / "bin") + os.pathsep + env["PATH"]
    subprocess.run([exe], cwd=stage, env=env, check=True, timeout=30)
    print(f"PASS PDFium ICC conversion for {out}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, required=True)
    parser.add_argument(
        "--xml-gzip",
        action="store_true",
        help="Exercise Chromium's XML and gzip adapters on every application link",
    )
    parser.add_argument(
        "--pdfium",
        action="store_true",
        help="Also compile and run PDFium ICC conversions",
    )
    for product in check_graph.TARGETS:
        parser.add_argument("--" + product, type=Path, required=True)
    args = parser.parse_args()
    if os.environ.get("MSYSTEM") != "UCRT64":
        parser.error("run from UCRT64")
    prefix = args.prefix.resolve()
    installed = check_graph.installed_libraries(prefix)
    with tempfile.TemporaryDirectory() as tmp:
        for product, target in check_graph.TARGETS.items():
            out = getattr(args, product).resolve()
            stage = Path(tmp).resolve()
            if args.pdfium:
                check_icc(out, stage, prefix)
            adapters = build_xml_gzip(out, stage) if args.xml_gzip else ()
            extra = XML_GZIP_DLLS if adapters else ()
            targets = (target, "chrome_renderer") if target == "chrome" else (target,)
            for name in targets:
                exe, count = build(out, name, stage, installed, adapters)
                audit(exe, prefix / "bin", extra)
                print(
                    f"PASS {name} resolved {count} link inputs and loaded "
                    f"{len(check_modules.MEDIA_DLLS) + len(extra)} shared DLLs"
                )


if __name__ == "__main__":
    main()
