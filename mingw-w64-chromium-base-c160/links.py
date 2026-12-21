"""Reproduce the lite archive's relative symbolic links as copies on Windows."""
import shutil
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
for line in Path(__file__).with_name("links").read_text().splitlines():
    name, relative = line.split("\t")
    link = root / name
    target = (link.parent / relative).resolve(strict=True)
    if not link.resolve().is_relative_to(root) or not target.is_relative_to(root):
        raise ValueError(f"link outside source directory: {name}")
    link.parent.mkdir(parents=True, exist_ok=True)
    if target.is_dir():
        shutil.copytree(target, link)
    else:
        shutil.copy2(target, link)
