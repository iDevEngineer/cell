"""Cell's installer must never replace a third-party cell command."""
from pathlib import Path
import importlib.util
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cell_install", ROOT / "scripts/install-cli.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class InstallTests(unittest.TestCase):
    def test_install_and_repeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = module.install_cli(ROOT, home, str(home / "other"))
            self.assertTrue(path.is_symlink())
            self.assertEqual(path.resolve(), (ROOT / "bin/cell").resolve())
            self.assertEqual(module.install_cli(ROOT, home, str(home / "other")), path)

    def test_existing_destination_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            destination = home / ".local/bin/cell"
            destination.parent.mkdir(parents=True)
            destination.write_text("other program")
            with self.assertRaises(FileExistsError):
                module.install_cli(ROOT, home, str(home / "unused"))
            self.assertEqual(destination.read_text(), "other program")

    def test_existing_path_and_dangling_symlink_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            other = home / "other"
            other.mkdir()
            existing = other / "cell"
            existing.symlink_to(other / "missing")
            with self.assertRaises(FileExistsError):
                module.install_cli(ROOT, home, str(other))
            self.assertTrue(existing.is_symlink())
            self.assertFalse((home / ".local/bin/cell").exists())

    def test_private_data_pointer_is_explicit_and_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            older, other = home / "prior", home / "other"
            older.mkdir(mode=0o700); other.mkdir(mode=0o700)
            self.assertEqual(module.preserve_data_root(older, home), older.resolve())
            self.assertEqual(module.data_root(home), older.resolve())
            with self.assertRaises(FileExistsError):
                module.preserve_data_root(other, home)
            pointer = home / ".config/cell/agent-data-root"
            self.assertEqual(pointer.stat().st_mode & 0o777, 0o600)
            pointer.chmod(0o644)
            with self.assertRaises(ValueError):
                module.data_root(home)

if __name__ == "__main__": unittest.main()
