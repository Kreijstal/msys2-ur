#!/usr/bin/env python3
"""Build VSCodium's native Node modules with GCC.

build_native.py NODE_MODULES HOST_EXE [MODULE...]

Each .node file imports Node-API from HOST_EXE (the program that loads it).
"""
import concurrent.futures as cf, os, pathlib, re, subprocess, sys

ADDON = ["NAPI_CPP_EXCEPTIONS", "NODE_API_SWALLOW_UNTHROWABLE_EXCEPTIONS"]
MODULES = {  # module: [(output, sources, defines, libraries)]
    "@parcel/watcher": [("watcher", "src/binding.cc src/Watcher.cc src/Backend.cc src/DirTree.cc src/Glob.cc src/Debounce.cc src/watchman/BSER.cc "
                         "src/watchman/WatchmanBackend.cc src/shared/BruteForceBackend.cc src/windows/WindowsBackend.cc src/windows/win_utils.cc",
                         ["NAPI_DISABLE_CPP_EXCEPTIONS", "WATCHMAN", "WINDOWS", "BRUTE_FORCE"], "")],
    "@vscode/deviceid": [("windows", "src/windows.cc", [], "")],
    "@vscode/native-watchdog": [("watchdog", "src/watchdog.cc", [], "")],
    "@vscode/spdlog": [("spdlog", "src/main.cc src/logger.cc", ADDON + ["SPDLOG_WCHAR_FILENAMES", "FMT_CONSTEVAL="], "")],
    "@vscode/sqlite3": [("vscode-sqlite3", "src/backup.cc src/database.cc src/node_sqlite3.cc src/statement.cc", ADDON, "-lsqlite3")],
    "@vscode/windows-ca-certs": [("crypt32", "crypt32.cc", ADDON, "-lcrypt32")],
    "@vscode/windows-mutex": [("CreateMutex", "src/main.cc src/mutex.cc", ADDON, "")],
    "@vscode/windows-process-tree": [("windows_process_tree", "src/addon.cc src/cpu_worker.cc src/process.cc src/process_worker.cc src/process_commandline.cc", ADDON, "-lpsapi")],
    "@vscode/windows-registry": [("winregistry", "src/winregistry.cc", [], "")],
    "@vscodium/native-keymap": [("keymapping", "src/string_conversion.cc src/keymapping.cc src/keyboard_win.cc", [], "-lole32 -luuid")],
    "@vscodium/policy-watcher": [("vscodium-policy-watcher", "src/main.cc src/windows/PolicyWatcher.cc src/windows/StringPolicy.cc src/windows/NumberPolicy.cc "
                                  "src/windows/BooleanPolicy.cc src/windows/UnionPolicy.cc", ADDON + ["WINDOWS"], "-luserenv")],
    "bufferutil": [("bufferutil", "src/bufferutil.c", [], "")],
    "kerberos": [("kerberos", "src/kerberos.cc src/win32/kerberos_sspi.cc src/win32/kerberos_win32.cc", ["NAPI_CPP_EXCEPTIONS"], "-lcrypt32 -lsecur32 -lshlwapi")],
    "native-is-elevated": [("iselevated", "src/iselevated.cc", [], "")],
    "node-pty": [("conpty", "src/win/conpty.cc src/win/path_util.cc", ADDON, "-lshlwapi"),
                 ("conpty_console_list", "src/win/conpty_console_list.cc", ADDON, "")],
    "utf-8-validate": [("validation", "src/validation.c", [], "")],
    "windows-foreground-love": [("foreground_love", "src/foreground-love.cc", [], "")],
}
FLAGS = os.environ.get("CFLAGS", "-O2 -pipe").split()
NODE = subprocess.run(["cygpath", "-am", os.environ["MINGW_PREFIX"] + "/include/node"], capture_output=True, text=True).stdout.strip()


def run(cmd, cwd):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors="replace")
    return None if p.returncode == 0 else p.stderr or p.stdout


def main(modules, exe, *only):
    modules = pathlib.Path(modules).resolve()
    work = modules / ".native"
    work.mkdir(exist_ok=True)
    exports = subprocess.run(["objdump", "-p", exe], capture_output=True, text=True, check=True).stdout
    names = sorted(set(re.findall(r"\s((?:napi|node_api|uv)_\w+)$", exports, re.M)))
    (work / "host.def").write_text(f"LIBRARY {pathlib.Path(exe).name}\nEXPORTS\n" + "".join(f"  {n}\n" for n in names))
    if e := run(["dlltool", "-d", "host.def", "-l", "libhost.dll.a"], work):
        raise SystemExit(e)

    def build(job):
        module, (name, sources, defines, libs) = job
        root = modules / module
        api = next((d for d in (root / "node_modules/node-addon-api", modules / "node-addon-api") if d.exists()), None)
        out = root / "build/Release"
        out.mkdir(parents=True, exist_ok=True)
        objs = []
        for s in sources.split():
            o = out / (name + "-" + s.replace("/", "-") + ".o")
            cc = ["gcc"] if s.endswith(".c") else ["g++", "-std=gnu++20", "-include", "string"]
            inc = [NODE, str(api), str(root / "src"), str(root / "deps/spdlog/include")]
            e = run([*cc, *FLAGS, *(f"-D{d}" for d in ["BUILDING_NODE_EXTENSION", f"NODE_GYP_MODULE_NAME={name}", "NOMINMAX", *defines]),
                     *(f"-I{i}" for i in inc), "-c", s, "-o", str(o)], root)
            if e:
                return f"{module}: {s}", e
            objs.append(str(o))
        e = run(["g++", "-shared", "-s", *objs, str(work / "libhost.dll.a"), *libs.split(), "-o", str(out / f"{name}.node")], root)
        for o in objs:
            os.unlink(o)
        return f"{module}: {name}", e

    jobs = [(m, t) for m, ts in MODULES.items() for t in ts if not only or m in only]
    bad = 0
    with cf.ThreadPoolExecutor(os.cpu_count()) as pool:
        for what, e in pool.map(build, jobs):
            print("FAIL" if e else "ok  ", what)
            if e:
                bad = 1
                print("\n".join([l for l in e.splitlines() if "error" in l or "undefined" in l or "multiple" in l][:12]) or e[:2000])
    return bad


sys.exit(main(*sys.argv[1:]))
