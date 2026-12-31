#!/usr/bin/python3
"""Exercise an extracted release without access to its build checkout or real user state."""
import base64
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest


class StandalonePackage(unittest.TestCase):
    def test_relocated_release(self):
        with tempfile.TemporaryDirectory(prefix="cpkg-", dir="/tmp") as directory:
            root = Path(directory).resolve()
            home = root / "home"
            home.mkdir(mode=0o700)
            target = root / "Extracted Cell"
            target.mkdir()
            artifact = Path(sys.argv[1]).resolve()
            if artifact.is_dir():
                subprocess.run(["/usr/bin/ditto", str(artifact), str(target/"Cell.app")], check=True)
            else:
                subprocess.run(["/usr/bin/ditto", "-x", "-k", str(artifact), str(target)], check=True)
            bundle = target / "Cell.app"
            runtime = bundle / "Contents/Resources/Cell"
            cli = runtime / "bin/cell"
            installer = runtime / "scripts/install-cli.py"
            env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8", "TMPDIR":str(root)}
            def run(*argv, input=None):
                completed = subprocess.run([str(a) for a in argv], cwd=root, env=env, input=input,
                                           text=True, capture_output=True, timeout=20)
                self.assertEqual(completed.returncode, 0, completed.stderr[-2000:])
                return completed.stdout
            def data(*argv):
                return json.loads(run(*argv))
            run("/usr/bin/codesign", "--verify", "--deep", "--strict", bundle)
            for required in ("LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt", "fonts/OFL.txt"):
                self.assertTrue((bundle/"Contents/Resources"/required).is_file(),required)
            for forbidden in (".git", "workspaces", ".agent-state", ".agent-session", "__pycache__", ".toolchain"):
                self.assertFalse(any(bundle.rglob(forbidden)), forbidden)
            # Fresh user state created outside the signed bundle.
            info = data(cli,"workspace-create","fresh")
            new = home/"Library/Application Support/Cell/workspaces/fresh"
            self.assertEqual(info["path"],str(new.resolve()))
            self.assertEqual((new.parent.parent).stat().st_mode & 0o777,0o700)
            self.assertEqual(data(cli,"workspace-path","fresh"),info)
            self.assertEqual(data(cli,"dashboard")["workspaces"][0]["name"],"fresh")
            policy = bundle/"Contents/Helpers/cell-policy"
            self.assertTrue(data(policy,"fresh","/bin/echo","standalone")["allowed"])
            self.assertTrue((runtime/"bin/cell_guard.py").is_file())
            # Invoke the real sandbox helper only with a synthetic benign fixture;
            # no consent dialog, production jobs, agent clients or external SSH.
            # This verifies the guardian and policy-bearing bundle work after relocation.
            logs = root/"fixture-logs"; logs.mkdir(mode=0o700)
            outside = root/"outside"; outside.write_text("Fixture-private-sentinel")
            fixture = r"""
import importlib.machinery, importlib.util, json, pathlib, sys
loader=importlib.machinery.SourceFileLoader("bundled_cell",sys.argv[1])
spec=importlib.util.spec_from_loader(loader.name,loader)
cell=importlib.util.module_from_spec(spec); loader.exec_module(cell)
cwd,logs,outside=map(pathlib.Path,sys.argv[2:])
ok=cell.run_sandboxed(cwd,["/bin/echo","standalone-guard"],5,logs)
assert ok["state"]=="completed" and ok["exit_code"]==0
assert (logs/"stdout.log").read_text()=="standalone-guard\n"
blocked=cell.run_sandboxed(cwd,["/bin/cat",str(outside)],5,logs)
assert blocked["exit_code"]!=0 and "Fixture-private-sentinel" not in (logs/"stdout.log").read_text()
print(json.dumps({"guarded_job":True,"outside_read_denied":True}))
"""
            self.assertEqual(data("/usr/bin/python3","-I","-S","-c",fixture,cli,new,logs,outside),
                             {"guarded_job":True,"outside_read_denied":True})
            self.assertEqual(data(cli,"session","list"),[])
            mcp = runtime / "scripts/integrate-agent-mcp.py"
            requests = [
                {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"fixture","version":"1"}}},
                {"jsonrpc":"2.0","method":"notifications/initialized"},
                {"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"workspace_info","arguments":{}}}
            ]
            def probe(name):
                raw=run(mcp,name,input="\n".join(map(json.dumps,requests))+"\n")
                rows={v["id"]:v["result"] for v in map(json.loads,raw.splitlines())}
                self.assertEqual(rows[1]["serverInfo"]["name"],"cell-scoped")
                self.assertFalse(rows[2]["isError"])
                return json.loads(rows[2]["content"][0]["text"])
            self.assertEqual(probe("fresh")["name"],"fresh")
            run(installer)
            self.assertEqual((home/".local/bin/cell").resolve(),cli)
            # Simulate an earlier installation which used a source-root state and
            # its existing CLI symlink. No actual checkout, SSH key or user data is read.
            legacy = root/"existing-data"
            legacy.mkdir(mode=0o700)
            (legacy/"workspaces").mkdir(mode=0o700)
            ws=legacy/"workspaces/old"; ws.mkdir(mode=0o700)
            marker=ws/"keep.txt"; marker.write_text("Existing private workspace")
            reg=legacy/".agent-state/ssh-hosts/old"
            for folder in (legacy/".agent-state",reg.parent,reg):
                folder.mkdir(mode=0o700)
            # A valid public-key record using deterministic fixture bytes, no real private key.
            kind=b"ssh-ed25519"; blob=struct.pack(">I",len(kind))+kind+struct.pack(">I",32)+bytes(range(32))
            record={"alias":"fixture","address":"192.0.2.1","port":22,"user":"example","identity":"fixture_key",
                    "host_key":"ssh-ed25519 "+base64.b64encode(blob).decode(),
                    "fingerprint":"SHA256:"+base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("="),
                    "identity_stamp":[1,2,3,4,5]}
            host=reg/"fixture.json"; host.write_text(json.dumps(record)); host.chmod(0o600)
            (legacy/".agent-state/jobs").mkdir(mode=0o700)
            job=legacy/".agent-state/jobs"/("a"*32); job.mkdir(mode=0o700)
            request={"id":"a"*32,"workspace":"old","cwd":str(ws),"argv":["/bin/echo","kept"],"timeout":5,"created":"2026-12-31T00:00:00+00:00"}
            (job/"request.json").write_text(json.dumps(request))
            (job/"status.json").write_text(json.dumps({"state":"completed","updated":request["created"],"exit_code":0}))
            (job/"stdout.log").write_text("kept")
            for f in job.iterdir(): f.chmod(0o600)
            old=legacy/"bin/cell"; old.parent.mkdir();old.write_text("# previous Cell\n"); old.chmod(0o700)
            link=home/".local/bin/cell";link.unlink();link.symlink_to(old)
            run(installer,"--data-root",legacy,"--replace-owned",old)
            self.assertEqual(link.resolve(),cli)
            self.assertEqual(data(cli,"workspace-path","old")["path"],str(ws))
            self.assertEqual(probe("old")["name"],"old")
            self.assertEqual(data(cli,"ssh-host-list","old")[0]["alias"],"fixture")
            self.assertEqual(data(cli,"dashboard","a"*32)["stdout"],"kept")
            self.assertEqual(json.loads(host.read_text()),record)
            self.assertTrue(marker.is_file());self.assertTrue(new.is_dir())
            self.assertEqual((home/".config/cell/agent-data-root").stat().st_mode & 0o777,0o600)
            self.assertFalse(any(bundle.rglob("__pycache__")))
            run("/usr/bin/codesign","--verify","--deep","--strict",bundle)
            print("Relocated signed app: fresh workspace, pinned policy, guarded fixture, outside read denied, scoped MCP, session list, CLI installation and prior workspace/job/SSH registry preserved")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: test-standalone-package.py Cell.app-or-archive.zip")
    unittest.main(argv=[sys.argv[0]])
