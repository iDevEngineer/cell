#!/usr/bin/python3
"""Explicit local release stages: preflight, Developer ID sign, then Apple notarisation.

No passwords or API keys are accepted. Use a local Keychain identity and a
named notarytool Keychain profile. Building, signing and notarising are separate
operations; none of them publishes or installs the app.
"""
import argparse
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
APP_ID = "com.syncedco.cell"
HELPER_ID = APP_ID + ".policy"
TEAM = re.compile(r"Developer ID Application: .+ \(([A-Z0-9]{10})\)\Z")


def run(*args, capture=False):
    return subprocess.run([str(a) for a in args], check=True, text=True,
                          capture_output=capture)


def identity():
    name = os.environ.get("CELL_SIGN_IDENTITY", "")
    match = TEAM.fullmatch(name)
    if not match:
        raise ValueError("Set CELL_SIGN_IDENTITY to the exact Developer ID Application identity name")
    output = run("/usr/bin/security", "find-identity", "-v", "-p", "codesigning", capture=True).stdout
    ids = [m[1] for line in output.splitlines()
           if (m := re.fullmatch(r'\s*\d+\) ([0-9A-F]{40}) "(.*)"\s*', line)) and m[2] == name]
    if len(ids) != 1:
        raise ValueError("Expected exactly one matching valid Developer ID Application identity")
    return ids[0], match[1]


def profile():
    name = os.environ.get("CELL_NOTARY_PROFILE", "")
    if not name or any(ord(c) < 32 or ord(c) == 127 for c in name):
        raise ValueError("Set CELL_NOTARY_PROFILE to a named notarytool Keychain profile")
    return name


def bundle_paths(app):
    app = app.resolve(strict=True)
    if not app.is_dir() or app.name != "Cell.app":
        raise ValueError("Select the built Cell.app directory")
    with (app/"Contents/Info.plist").open("rb") as f:
        info = plistlib.load(f)
    if info.get("CFBundleIdentifier") != APP_ID or info.get("CFBundleExecutable") != "Cell":
        raise ValueError("Unexpected app identifier or executable")
    main = app/"Contents/MacOS/Cell"
    helper = app/"Contents/Helpers/cell-policy"
    for f in (main, helper):
        if not f.is_file() or f.is_symlink():
            raise ValueError("Missing or unsafe native executable")
    # Current release has exactly these two Mach-O files. If new native
    # components are added, explicitly review and sign them inside-out.
    found = set()
    for f in app.rglob("*"):
        if f.is_symlink():
            raise ValueError("Unexpected symlink in distribution bundle")
        if f.name in {".git", ".agent-state", ".agent-session", "workspaces", "__pycache__", ".toolchain"}:
            raise ValueError("Private state or build artifacts found in release bundle")
        if f.is_file():
            with f.open("rb") as file:
                magic = file.read(4)
            if magic in {bytes.fromhex(x) for x in ("feedface", "cefaedfe", "feedfacf", "cffaedfe", "cafebabe", "bebafeca", "cafebabf", "bfbafeca")}:
                found.add(f)
    if found != {main, helper}:
        raise ValueError("Unexpected native code inventory; review nested-signing order")
    for f in (main, helper):
        if run("/usr/bin/lipo", "-archs", f, capture=True).stdout.strip() != "arm64":
            raise ValueError("Expected Apple Silicon native executables")
    run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)
    return app, main, helper


def check_signed(app, team):
    app, _, helper = bundle_paths(app)
    for path, identifier in ((helper, HELPER_ID), (app, APP_ID)):
        info = run("/usr/bin/codesign", "-d", "--verbose=4", path, capture=True).stderr
        lines = info.splitlines()
        if ("Identifier="+identifier not in lines or "TeamIdentifier="+team not in lines
                or not any(line.startswith("Authority=Developer ID Application:") for line in lines)):
            raise ValueError("Unexpected Developer ID signature or team")
        if not re.search(r"^CodeDirectory .*flags=0x[0-9a-f]+\([^\n]*runtime[^\n]*\)", info, re.MULTILINE):
            raise ValueError("Hardened runtime not enabled")
        if not re.search(r"^Timestamp=", info, re.MULTILINE):
            raise ValueError("Secure timestamp absent")
        ent = run("/usr/bin/codesign", "-d", "--entitlements", "-", path, capture=True).stdout
        if ent.strip() and plistlib.loads(ent.encode()):
            raise ValueError("Unexpected entitlements; review before distribution")


def test_standalone(app_or_zip):
    run("/usr/bin/python3", ROOT/"scripts/test-standalone-package.py", app_or_zip)


def preflight(app):
    ident, team = identity()
    bundle_paths(app)
    run("/usr/bin/xcrun", "notarytool", "--version")
    print(f"Valid Developer ID identity; team {team}. Native inventory and signature checked.")
    print("No signing or network request performed.")


def sign(source, dest):
    ident, team = identity()
    source, _, _ = bundle_paths(source)
    dest = dest.absolute()
    if dest.name != "Cell.app" or dest.exists() or dest.is_symlink():
        raise ValueError("Specify a new output named Cell.app")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".cell-sign-", dir=dest.parent) as directory:
        app = Path(directory)/"Cell.app"
        run("/usr/bin/ditto", source, app)
        # Sign nested native helper first; sign enclosing bundle last.
        run("/usr/bin/codesign", "--force", "--options", "runtime", "--timestamp", "--sign", ident,
            "--identifier", HELPER_ID, app/"Contents/Helpers/cell-policy")
        run("/usr/bin/codesign", "--force", "--options", "runtime", "--timestamp", "--sign", ident,
            "--identifier", APP_ID, app)
        check_signed(app, team)
        test_standalone(app)
        app.rename(dest)
    print("Developer ID signed and hardened; not notarised or installed:", dest)


def notarise(source, dest):
    _, team = identity()
    profile_name = profile()
    check_signed(source, team)
    dest = dest.absolute()
    if dest.suffix != ".zip" or dest.exists() or dest.is_symlink():
        raise ValueError("Specify a new final ZIP path")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".cell-notary-", dir=dest.parent) as directory:
        root = Path(directory)
        app = root/"Cell.app"
        upload = root/"notary-upload.zip"
        result_zip = root/"final.zip"
        run("/usr/bin/ditto", source.resolve(), app)
        run("/usr/bin/ditto", "-c", "-k", "--keepParent", app, upload)
        # Deliberate external submission, never called by build/package/preflight.
        result = subprocess.run(["/usr/bin/xcrun", "notarytool", "submit", str(upload),
                                 "--keychain-profile", profile_name, "--wait", "--output-format", "json"],
                                text=True, capture_output=True)
        try:
            receipt = json.loads(result.stdout)
        except json.JSONDecodeError:
            raise ValueError("Apple submission returned no structured receipt; check the configured profile and network") from None
        print("Apple notarisation submission:", receipt.get("id", "unknown"),
              "status:", receipt.get("status", "unknown"))
        if result.returncode != 0 or receipt.get("status") != "Accepted":
            raise ValueError("Apple did not accept this submission; review notarytool log using its submission ID")
        run("/usr/bin/xcrun", "stapler", "staple", app)
        run("/usr/bin/xcrun", "stapler", "validate", app)
        check_signed(app, team)
        run("/usr/sbin/spctl", "--assess", "--type", "execute", "--verbose=4", app)
        if Path("/usr/bin/syspolicy_check").is_file():
            run("/usr/bin/syspolicy_check", "distribution", app)
        run("/usr/bin/ditto", "-c", "-k", "--keepParent", app, result_zip)
        # Confirm both signature and staple survive archive extraction.
        unpack = root/"unpacked"
        unpack.mkdir()
        run("/usr/bin/ditto", "-x", "-k", result_zip, unpack)
        check_signed(unpack/"Cell.app", team)
        run("/usr/bin/xcrun", "stapler", "validate", unpack/"Cell.app")
        test_standalone(result_zip)
        # Publish only to a newly created local path; do not replace existing files.
        os.link(result_zip, dest)
    run("/usr/bin/shasum", "-a", "256", dest)
    print("Notarised, stapled, verified ZIP (not published):", dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("preflight", "sign", "notarise"):
        tool = sub.add_parser(action)
        tool.add_argument("app", type=Path)
        if action != "preflight":
            tool.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "preflight":
            preflight(args.app)
        elif args.action == "sign":
            sign(args.app, args.output)
        else:
            notarise(args.app, args.output)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        # Never include raw command output from Keychain/notary authentication.
        if isinstance(exc, subprocess.CalledProcessError):
            print(f"Release stage failed (tool exit {exc.returncode}); no final artifact published.", file=sys.stderr)
        else:
            print(f"Release stage failed: {exc}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
