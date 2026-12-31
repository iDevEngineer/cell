#!/usr/bin/python3
"""Install the Cell CLI in the user's local bin without taking another tool's name."""
import argparse
import os
import tempfile
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "bin"))
from cell_paths import checked_data_directory, data_root

def install_cli(root=ROOT, home=None, search_path=None, replace_owned=None):
    home = Path.home() if home is None else Path(home)
    target = (Path(root) / "bin/cell").resolve(strict=True)
    if not target.is_file() or not os.access(target, os.X_OK):
        raise ValueError("Cell CLI is not executable")
    destination = home / ".local/bin/cell"
    path = os.environ.get("PATH", "") if search_path is None else search_path
    # Check both the installation location and every directory on PATH, including
    # broken aliases. Never take ownership of an existing unrelated executable.
    candidates = [destination, *(Path(p or ".") / "cell" for p in path.split(os.pathsep))]
    old = Path(replace_owned).resolve(strict=True) if replace_owned is not None else None
    for item in candidates:
        if item.exists() or item.is_symlink():
            owned = item.absolute() == destination.absolute() and old is not None and item.is_symlink() and item.resolve() == old
            if not owned and not (item.is_symlink() and item.resolve() == target):
                raise FileExistsError(f"Another cell command already exists at {item}; not overwritten.")
    if destination.is_symlink():
        if destination.resolve() == target:
            return destination
        # Only the explicitly identified, existing Cell link may be replaced.
        with tempfile.TemporaryDirectory(dir=destination.parent) as scratch:
            replacement = Path(scratch) / "cell"
            replacement.symlink_to(target)
            if not destination.is_symlink() or destination.resolve() != old:
                raise FileExistsError("Existing Cell link changed; not overwritten")
            os.replace(replacement, destination)
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Atomic creation: if another process claims the name first, fail safely.
    destination.symlink_to(target)
    return destination

def preserve_data_root(path, home=None):
    home = Path.home() if home is None else Path(home)
    root = checked_data_directory(path)
    pointer = home / ".config/cell/agent-data-root"
    pointer.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if pointer.exists() or pointer.is_symlink():
        if data_root(home) != root:
            raise FileExistsError("A different agent data directory is already configured")
        return root
    # Never overwrite an existing pointer, including a dangling symlink.
    fd = os.open(pointer, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(str(root) + "\n")
    return root


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=Path, help="Install CLI from this built Cell.app")
    parser.add_argument("--replace-owned", type=Path, help="Exact previous Cell CLI target; only replace its existing local symlink")
    parser.add_argument("--data-root", type=Path, help="Preserve an existing private Cell agent data directory in place")
    args = parser.parse_args()
    try:
        root = args.app / "Contents/Resources/Cell" if args.app else ROOT
        # Preserve data before switching a previous CLI that references it.
        if args.data_root:
            print(f"Cell agent data: {preserve_data_root(args.data_root)}")
        print(f"Cell CLI: {install_cli(root, replace_owned=args.replace_owned)}")
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
