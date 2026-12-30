#!/usr/bin/env python3
"""Link chosen binaries of a GN build with the shared engine DLL.

Run after `gn gen`. Everything the engine contains leaves the binaries' link
lines, so ninja no longer compiles it. Other targets are not touched.
"""
import argparse, pathlib, re

# The engine does not export Rust's support code or PEImage.
OWN = ("/libpe_image.a", "/liballoc_error_handler_impl.a")
VAR = re.compile(r"^  (\w+) = (.*)$")


def bare(path):
    return re.sub(r"_[0-9a-f]{8}\.rlib$", ".rlib", path.removeprefix("./"))


# Sandbox hooks run before other DLLs load, so an executable has them itself.
EXE = ("obj/sandbox/win/", "obj/sandbox/common/", "obj/sandbox/policy/libpolicy.a", "obj/sandbox/policy/libwin_hook_util.a")


def rewrite(ninja, binary, engine, implib, extra):
    lines = ninja.read_text(encoding="utf-8").split("\n")
    at = next(i for i, l in enumerate(lines) if re.match(rf"build (\./)?{re.escape(binary)}[ :]", l))
    head, rest = lines[at].split(": ", 1)
    explicit, *tail = re.split(r" (?=\|\|? )", rest)
    rule, *inputs = explicit.split()
    own = lambda x: x.endswith(OWN) or x.startswith(extra) or binary.endswith(".exe") and x.startswith(EXE)
    keep = [x for x in inputs if bare(x) not in engine or own(x)]
    gone = set(inputs) - set(keep)
    # Implicit and order-only inputs name the same archives and stamps.
    tail = [" ".join(w for w in t.split() if w in ("|", "||") or bare(w) not in engine or w.endswith(".rlib") or own(w)) for t in tail]
    lines[at] = head + ": " + " ".join([rule, *keep, *tail])
    for i in range(at + 1, len(lines)):
        m = VAR.match(lines[i])
        if not m:
            break
        if m[1] == "libs":
            lines[i] = f"  libs = {implib.replace(':', '$:')} {m[2]}"
    ninja.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"{binary}: {len(keep)} own inputs, {len(gone)} from the engine")


def loosen(out):
    """Archives and Rust libraries need not wait for the archives they use."""
    count = 0
    waits = re.compile(r"\.(a|rlib|linkdeps)$")
    for ninja in out.rglob("*.ninja"):
        lines = ninja.read_text(encoding="utf-8").split("\n")
        changed = False
        for i, line in enumerate(lines):
            if not line.startswith("build ") or " || " not in line:
                continue
            head, order = line.split(" || ", 1)
            rule = head.split(": ", 1)[1].split()[0].rpartition("_")[2] if ": " in head else ""
            if not re.search(r"(alink|solink|link|rlib)$", rule) and not rule == "module":
                continue
            left = [w for w in order.split() if not waits.search(w)]
            if len(left) != len(order.split()):
                lines[i] = head + (" || " + " ".join(left) if left else "")
                changed = True
                count += 1
        if changed:
            ninja.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"{count} libraries no longer wait for others")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=pathlib.Path, required=True)
    p.add_argument("--parts", type=pathlib.Path, required=True, help="list of the engine's objects")
    p.add_argument("--implib", required=True)
    p.add_argument("--own", action="append", default=[], help="keep the engine's parts below this path as well")
    p.add_argument("link", nargs="+", metavar="NINJA=BINARY")
    a = p.parse_args()
    engine = {bare(x) for x in a.parts.read_text().split() if x.startswith("obj/")}
    loosen(a.out)
    for link in a.link:
        ninja, binary = link.split("=")
        rewrite(a.out / "obj" / ninja, binary, engine, a.implib, tuple(a.own))


main()
