"""Locate immutable Cell code separately from the user's private agent data."""
import os
from pathlib import Path
import stat


def app_bundle(root):
    root = Path(root)
    contents = root.parent.parent
    if root.name == "Cell" and root.parent.name == "Resources" and contents.name == "Contents":
        return contents.parent
    return root / "dist/Cell.app"


def policy_path(root):
    app = app_bundle(root)
    if app == Path(root) / "dist/Cell.app":
        return Path(root) / "dist/cell-policy"
    return app / "Contents/Helpers/cell-policy"


def checked_data_directory(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("Agent data directory must be absolute")
    st = path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o022:
        raise ValueError("Agent data directory must be owned by you and not writable by other users")
    return path.resolve()


def private_directory(path):
    """Broker and interactive launchers share the same private state boundary."""
    path = Path(path)
    st = path.lstat()
    if (not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid()
        or stat.S_IMODE(st.st_mode) != 0o700):
        raise ValueError("Cell state and workspace roots must be user-owned directories with mode 0700: " + str(path))
    return path.resolve()


def data_root(home=None):
    """An explicit pointer preserves existing workspaces without copying or moving them."""
    home = Path.home() if home is None else Path(home)
    pointer = home / ".config/cell/agent-data-root"
    try:
        fd = os.open(pointer, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        root = home / "Library/Application Support/Cell"
        if root.exists() or root.is_symlink():
            return checked_data_directory(root)
        return root
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise ValueError("Agent data pointer must be a private file owned by you")
        raw = f.read(4097)
    if len(raw) > 4096:
        raise ValueError("Agent data pointer is too long")
    value = raw.decode("utf-8").removesuffix("\n")
    if not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("Invalid agent data pointer")
    return checked_data_directory(value)
