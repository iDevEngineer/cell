"""Release guardrail tests use synthetic bundle files and mock signing commands."""
import importlib.util
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("release_macos", ROOT/"scripts/release-macos.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)
NAME = "Developer ID Application: Fixture Ltd (ABCDEFGHIJ)"
HASH = "A" * 40


class ReleaseTests(unittest.TestCase):
    @patch.object(release, "run")
    def test_identity_must_be_exact_unique_developer_id(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, f'  1) {HASH} "{NAME}"\n', "")
        with patch.dict(os.environ, {"CELL_SIGN_IDENTITY": NAME}):
            self.assertEqual(release.identity(), (HASH, "ABCDEFGHIJ"))
            run.return_value.stdout *= 2
            with self.assertRaises(ValueError):
                release.identity()
        with patch.dict(os.environ, {"CELL_SIGN_IDENTITY": "Apple Development: Fixture"}):
            with self.assertRaises(ValueError):
                release.identity()

    @patch.object(release, "run")
    def test_native_inventory_rejects_additional_mach_o_or_private_state(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, "arm64\n", "")
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory)/"Cell.app"
            main = app/"Contents/MacOS/Cell"
            helper = app/"Contents/Helpers/cell-policy"
            for file in (main, helper):
                file.parent.mkdir(parents=True)
                file.write_bytes(bytes.fromhex("cffaedfe"))
            with (app/"Contents/Info.plist").open("wb") as file:
                plistlib.dump({"CFBundleIdentifier":release.APP_ID,"CFBundleExecutable":"Cell"},file)
            self.assertEqual(release.bundle_paths(app),(app.resolve(),main.resolve(),helper.resolve()))
            extra = main.parent/"extra"
            extra.write_bytes(bytes.fromhex("cffaedfe"))
            with self.assertRaises(ValueError):
                release.bundle_paths(app)
            extra.unlink()
            private = app/"workspaces"
            private.mkdir()
            with self.assertRaises(ValueError):
                release.bundle_paths(app)

    @patch.object(release, "run")
    @patch.object(release, "bundle_paths")
    def test_signature_requires_exact_team_runtime_timestamp_and_no_extra_entitlements(self, paths, run):
        app = Path("/fixture/Cell.app"); helper = app/"Contents/Helpers/cell-policy"
        paths.return_value = (app, app/"Contents/MacOS/Cell", helper)

        def signature(*args, capture=False):
            if "--entitlements" in args:
                return subprocess.CompletedProcess(args, 0, "", "")
            identifier = release.HELPER_ID if args[-1] == helper else release.APP_ID
            return subprocess.CompletedProcess(args, 0, "",
                f"Identifier={identifier}\nTeamIdentifier=ABCDEFGHIJ\nAuthority=Developer ID Application: Fixture\n"
                "CodeDirectory v=20500 size=238 flags=0x10000(runtime) hashes=1+2\nTimestamp=fixture\n")

        run.side_effect = signature
        release.check_signed(app, "ABCDEFGHIJ")
        with self.assertRaises(ValueError):
            release.check_signed(app, "ABCDEFGHI")
        def unhardened(*args, **kwargs):
            result = signature(*args, **kwargs)
            result.stderr = result.stderr.replace("runtime", "adhoc")
            return result
        run.side_effect = unhardened
        with self.assertRaises(ValueError):
            release.check_signed(app, "ABCDEFGHIJ")
        def entitled(*args, **kwargs):
            result = signature(*args, **kwargs)
            if "--entitlements" in args:
                result.stdout = plistlib.dumps({"com.apple.security.get-task-allow":True}).decode()
            return result
        run.side_effect = entitled
        with self.assertRaises(ValueError):
            release.check_signed(app, "ABCDEFGHIJ")


if __name__ == "__main__":
    unittest.main()
