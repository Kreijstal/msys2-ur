"""Generate Qt's own Mojo, extension, resource and moc files in a GN graph."""

import argparse
import os
import shlex
import subprocess
from pathlib import Path

REQUIRED = {
    "gen/qtwebengine/qt_webengine_resources.pak",
    "gen/qtwebengine/browser/extensions/resources/extensions_ui_qt_resources.pak",
    "gen/qtwebengine/browser/qtwebchannel.mojom.h",
    "gen/qtwebengine/browser/qtwebenginepage.mojom.h",
    "gen/qtwebengine/common/renderer_configuration.mojom.h",
    "gen/qtwebengine/common/plugin.mojom.h",
    "gen/qtwebengine/common/media/webrtc_logging.mojom.h",
    "gen/qtwebengine/userscript/userscript.mojom.h",
    "gen/qtwebengine/browser/extensions/webui/extensions_ui_qt.mojom.h",
    "gen/qtwebengine/common/extensions/api/generated_schemas.h",
    "gen/qtcore/.moc/moc_resource_request_body_qt.cpp",
}


def generated(inputs):
    targets = {line.strip().replace("\\", "/") for line in inputs.splitlines()}
    missing = REQUIRED - targets
    if missing:
        raise ValueError(f"Missing Qt targets {sorted(missing)}")
    return sorted(
        t
        for t in targets
        if t.startswith(("gen/qtcore/", "gen/qtwebengine/"))
        and t.endswith((".cc", ".cpp", ".h", ".moc", ".pak"))
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    ninja = ["ninja", "-C", str(args.out)]
    inputs = subprocess.check_output(
        [*ninja, "-t", "inputs", "QtWebEngineCore"], text=True
    )
    targets = generated(inputs)
    flags = shlex.split(os.environ.get("NINJAFLAGS", "-j2"))
    # Stay under Windows' command line length when names grow.
    for offset in range(0, len(targets), 100):
        subprocess.run([*ninja, *flags, *targets[offset : offset + 100]], check=True)
    for name in targets:
        if not (args.out / name).is_file():
            raise ValueError(f"Build did not generate {name}")
    for name in REQUIRED:
        if not (args.out / name).stat().st_size:
            raise ValueError(f"Empty Qt output {name}")
    print(f"PASS {len(targets)} generated Qt files")


if __name__ == "__main__":
    main()
