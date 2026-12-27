#!/usr/bin/env python3
"""Collect the shared engine's parts from Electron's GN build, then link them.

link_engine.py plan OUT EXTRAS     write OUT/engine.ninja and OUT/engine-parts.txt
link_engine.py link OUT DEF DEST   link DEST/engine-*.dll and its import library

Electron's executable names nearly every part. EXTRAS lists the GN targets
that only Chromium or Qt WebEngine needs.
"""
import pathlib, re, subprocess, sys

APP = ("obj/chrome/", "obj/electron/", "obj/third_party/electron_node/",
       # Its hooks run before other DLLs load, so it stays in the executable.
       "obj/content/sandbox_helper_win/")
VAR = re.compile(r"^  (\w+) = (.*)$")


def edge(out):
    lines = (out / "obj/electron/electron_app.ninja").read_text(encoding="utf-8").split("\n")
    at = next(i for i, l in enumerate(lines) if re.match(r"build (\./)?electron\.exe[ :]", l))
    names = lines[at].split(": ", 1)[1].split(" | ")[0].split(" || ")[0].split()[1:]
    var = {}
    for l in lines[at + 1:]:
        if not l.startswith("  "):
            break
        if m := VAR.match(l):
            var[m[1]] = m[2].replace("$:", ":").split()
    return names, var


def objects(out, target):
    """What a target adds to a link: its archive or its object files."""
    folder, name = target.removeprefix("//").split(":")
    text = (out / f"obj/{folder}/{name}.ninja").read_text(encoding="utf-8")
    made = [w.removeprefix("./") for l in text.split("\n") if l.startswith("build ") for w in l[6:].split(": ")[0].split()]
    found = [w for w in made if w.endswith(".a")] or [w for w in made if w.endswith(".o")]
    if not found:
        raise SystemExit(f"{target} has nothing to link")
    return found


def parts(out, extras):
    names, var = edge(out)
    more = [w for t in extras.read_text().split("\n") if t.startswith("//") for w in objects(out, t)]
    every = dict.fromkeys(more + names + var["rlibs"])
    return [w for w in every if w.startswith("obj/") and w.endswith((".o", ".a", ".rlib")) and not w.startswith(APP)]


def plan(out, extras):
    found = parts(out, extras)
    # Copies of Rust's standard library, made during the build.
    rust = [w for w in edge(out)[1]["rlibs"] if not w.startswith("obj/")]
    (out / "engine-parts.txt").write_text("\n".join(found) + "\n", newline="\n")
    (out / "engine.ninja").write_text("include build.ninja\nbuild engine_parts: phony " + " ".join(found + rust) + "\n", newline="\n")
    print(len(found), "parts")


def link(out, definition, dest):
    name = re.match(r"LIBRARY (\S+)\.dll", definition.read_text())[1]
    symbols = [l.split() for l in definition.read_text().split("\n")[2:] if l.strip()]
    _, var = edge(out)
    # As gcc_link_wrapper.py does.
    libs = [w[:-4] if w.startswith("-l") and w.endswith(".lib") else w for w in var["libs"]]
    sysroot = [w for w in var["rlibs"] if not w.startswith("obj/")]
    rsp = ["-Wl,-u," + s[0] for s in symbols] + ["-Wl,--start-group"] + (out / "engine-parts.txt").read_text().split() + libs + sysroot + ["-Wl,--end-group"]
    (out / "engine.rsp").write_text("\n".join(rsp) + "\n", newline="\n")
    dest.mkdir(parents=True, exist_ok=True)
    # Applications bring their own PEImage, which the sandbox uses before DLLs load.
    public = out / "engine-public.def"
    public.write_text("".join(l + "\n" for l in definition.read_text().split("\n") if l and "4base3win7PEImage" not in l), newline="\n")
    # dlltool puts the output path it is given into symbol names.
    subprocess.run(["dlltool", "-m", "i386:x86-64", "-d", str(public), "-l", f"lib{name}.dll.a"], cwd=dest, check=True)
    subprocess.run(["g++", "-shared", "-Wl,--subsystem,windows:5.02", "-o", str(dest / f"{name}.dll"), "@engine.rsp", str(definition)], cwd=out, check=True)
    print(f"{name}.dll: {len(symbols)} exports")


if __name__ == "__main__":
    what, *args = sys.argv[1:]
    {"plan": plan, "link": link}[what](*(pathlib.Path(a).resolve() for a in args))
