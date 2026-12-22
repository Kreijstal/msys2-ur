"""Compile Chromium's WebUI cache lookup before the Blink tools have linked.

Only GRIT's map declarations depend exclusively on the list of outputs.
Keep intermediate descriptors outside the real graph. Generating bytecode,
resource packs and the map definitions remains part of the browser build.
"""

import argparse
import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

import check_objects

NAME = "webui_bundled_code_cache_map"


def generated(name):
    path = Path(name)
    if path.parts[:1] != ("gen",) or ".." in path.parts:
        raise ValueError(f"Unexpected output path {path}")
    return path


def read_graph(lines):
    outputs, manifests, descriptors = {}, {}, {}
    for line in lines:
        if "code_cache" not in line:
            continue
        if line.startswith("build gen/") and ".code_cache:" in line:
            manifest, *files = line.split(": ", 1)[0].split()[1:]
            if not manifest.endswith("_manifest.json") or manifest in outputs:
                raise ValueError(f"Unexpected cache manifest {manifest}")
            outputs[manifest] = files
        elif "/generate_code_cache.py --util_path " in line:
            # Mirror the file names in generate_code_cache.py without running V8.
            args = shlex.split(line[line.index("--util_path ") :])
            path = args[args.index("--out_manifest") + 1]
            base = args[args.index("--out_folder") + 1]
            files = [f + ".code_cache" for f in args[args.index("--in_files") + 1 :]]
            generated(base)
            if path in manifests:
                raise ValueError(f"Duplicate cache manifest {path}")
            manifests[path] = {"base_dir": base, "files": files}
        elif (
            "/generate_grd.py --out-grd " in line and "code_cache_resources.grd" in line
        ):
            args = shlex.split(line[line.index("--out-grd ") :])
            descriptors[generated(args[1])] = args
    if not manifests or manifests.keys() != outputs.keys():
        raise ValueError("Missing WebUI cache rules or outputs")
    for path, data in manifests.items():
        expected = [data["base_dir"] + "/" + f for f in data["files"]]
        if expected != outputs[path]:
            raise ValueError(f"Cache input/output mismatch for {path}")
    return manifests, descriptors


def write_maps(source, out, work):
    sys.path.insert(0, str(source / "tools/grit"))
    from grit import grd_reader
    from grit.format import resource_map

    with (out / "toolchain.ninja").open(encoding="utf-8") as lines:
        manifests, descriptors = read_graph(lines)
    for path, data in manifests.items():
        target = work / generated(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data))
    grds = [path for path in descriptors if path.suffix == ".grd"]
    if len(grds) != 9:
        raise ValueError(f"Expected nine Chromium 160 maps, found {len(grds)}")
    for path, args in descriptors.items():
        (work / path).parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                sys.executable,
                "-B",
                source / "ui/webui/resources/tools/generate_grd.py",
                *args,
            ],
            cwd=work,
            check=True,
        )
    gen = work / "gen"
    os.environ.update(root_gen_dir=str(gen), root_src_dir=str(source))
    for path in grds:
        root = grd_reader.Parse(
            str(work / path),
            first_ids_file=str(out / "gen/tools/gritsettings/default_resource_ids"),
            predetermined_ids_file=str(
                source / "tools/gritsettings/startup_resources_win.txt"
            ),
            defines={"SHARED_INTERMEDIATE_DIR": str(gen)},
            target_platform="win32",
        )
        root.SetOutputLanguage("en")
        root.RunGatherers()
        root.InitializeIds()
        (header,) = (
            n for n in root.GetOutputFiles() if n.GetType() == "resource_map_header"
        )
        folder = gen / ("chrome" if path.parts[1] == "chrome" else "ui/webui/resources")
        target = folder / header.GetFilename()
        target.parent.mkdir(parents=True, exist_ok=True)
        render = resource_map.GetFormatter("resource_map_header")
        target.write_text(render(root, "en", None, str(folder)), encoding="utf-8")
        installed = out / target.relative_to(work)
        if installed.exists() and installed.read_text() != target.read_text():
            raise ValueError(f"Header differs from the native build: {installed}")
    return gen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--headers-only", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        gen = write_maps(args.source.resolve(), out, Path(tmp).resolve())
        print("PASS nine WebUI GRIT headers", flush=True)
        if args.headers_only:
            return
        path = f"obj/chrome/renderer/webui/impl/{NAME}.o"
        command = check_objects.compile_rules(out, [path])[path] + f' -I"{gen}"'
        check_objects.prepare(out, {NAME: command})
        (out / "private-check").mkdir(exist_ok=True)
        subprocess.run(command + f" -o private-check/{NAME}.o", check=True, cwd=out)
        print(f"PASS {NAME}.o")


if __name__ == "__main__":
    main()
