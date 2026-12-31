#!/usr/bin/python3
"""Install the Cell CLI in the user's local bin without taking another tool's name."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]

def install_cli(root=ROOT, home=None, search_path=None):
    home = Path.home() if home is None else Path(home)
    target = (Path(root) / "bin/cell").resolve(strict=True)
    if not target.is_file() or not os.access(target, os.X_OK):
        raise ValueError("Cell CLI is not executable")
    destination = home / ".local/bin/cell"
    path = os.environ.get("PATH", "") if search_path is None else search_path
    # Check both the installation location and every directory on PATH, including
    # broken aliases. Never take ownership of an existing unrelated executable.
    candidates = [destination, *(Path(p or ".") / "cell" for p in path.split(os.pathsep))]
    for item in candidates:
        if item.exists() or item.is_symlink():
            if not (item.is_symlink() and item.resolve() == target):
                raise FileExistsError(f"Another cell command already exists at {item}; not overwritten.")
    if destination.is_symlink():
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Atomic creation: if another process claims the name first, fail safely.
    destination.symlink_to(target)
    return destination

if __name__ == "__main__":
    try:
        print(f"Cell CLI: {install_cli()}")
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
