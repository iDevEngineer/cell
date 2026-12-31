"""Local integration checks: no model calls, credentials or approved execution."""
import os
import importlib.machinery
import importlib.util
import json
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]

def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod

MCP = load("scoped_mcp", ROOT / "scripts" / "integrate-agent-mcp.py")
LAUNCHER = load("scoped_launcher", ROOT / "scripts" / "integrate-agent")

class ScopedIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.broker = MCP.load_broker()
        self.broker.STATE = self.root / "state"
        self.broker.WORKSPACES = self.root / "workspaces"
        self.broker.JOBS = self.broker.STATE / "jobs"
        self.broker.workspace("alpha", True)
        self.broker.workspace("beta", True)
        for ident, workspace, output in [("a"*32, "alpha", "alpha result"),
                                        ("b"*32, "beta", "simulated private beta result")]:
            job = self.broker.JOBS / ident
            job.mkdir()
            self.broker.write_json(job / "request.json", {"id": ident, "workspace": workspace, "argv": ["/bin/echo"]})
            self.broker.write_json(job / "status.json", {"state": "running"})
            (job / "stdout.log").write_text(output)
        self.scope = MCP.ScopedWorkspace("alpha", self.broker)

    def tearDown(self):
        self.tmp.cleanup()

    def test_workspace_info_and_history_are_scoped(self):
        info = self.scope.call("workspace_info", {})
        self.assertEqual(info["name"], "alpha")
        self.assertEqual(info["preferred_execution"], "cell")
        self.assertIn("CELL_EXECUTION_POLICY_V1", info["execution_guidance"])
        self.assertEqual([x["request"]["workspace"] for x in self.scope.call("run_history", {})], ["alpha"])
        with self.assertRaises(ValueError):
            self.scope.call("run_history", {"name": "beta"})

    def test_cannot_see_other_workspace_or_cancel_its_job(self):
        a = "a"*32; b = "b"*32
        self.assertEqual(self.scope.call("run_status", {"id": a})["stdout"], "alpha result")
        for tool in ["run_status", "run_cancel"]:
            for ident in [b, "c"*32, "../beta", None]:
                with self.assertRaisesRegex(ValueError, "Unknown job"):
                    self.scope.call(tool, {"id": ident})
        self.assertFalse((self.broker.JOBS / b / "cancel").exists())
        self.assertTrue(self.scope.call("run_cancel", {"id": a})["cancel_requested"])
        self.assertTrue((self.broker.JOBS / a / "cancel").exists())

    def test_start_delegates_exact_argv_and_fixed_scope(self):
        with mock.patch.object(self.broker, "start", return_value={"state": "awaiting_approval"}) as start:
            args = ["/bin/echo", "hello; untouched"]
            self.assertEqual(self.scope.call("run_start", {"argv": args})["state"], "awaiting_approval")
            start.assert_called_once_with("alpha", args, 120)
            with self.assertRaises(ValueError):
                self.scope.call("run_start", {"name": "beta", "argv": args})
            start.assert_called_once()

    def test_workspace_management_not_exposed_to_scoped_clients(self):
        self.assertEqual({x["name"] for x in MCP.tool_list()},
                         {"workspace_info", "run_start", "run_status", "run_cancel", "run_history", "ssh_hosts", "ssh_known_host_keys", "ssh_host_add", "ssh_host_remove", "ssh_run_start"})
        with self.assertRaises(ValueError):
            self.scope.call("workspace_create", {"name": "gamma"})

    def test_ssh_tools_fixed_workspace_and_no_unscoped_access(self):
        with mock.patch.object(self.broker,"ssh_hosts",return_value=[]) as ls:
            self.scope.call("ssh_hosts",{});ls.assert_called_once_with("alpha")
            with self.assertRaises(ValueError):self.scope.call("ssh_hosts",{"name":"beta"})
        with mock.patch.object(self.broker,"ssh_host_add",return_value={"state":"queued_approval"}) as add:
            args={"alias":"host","address":"127.0.0.1","port":22,"user":"demo","host_key":"public-key","identity":"fixture"}
            self.scope.call("ssh_host_add",args);add.assert_called_once_with("alpha",**args)
            with self.assertRaises(ValueError):self.scope.call("ssh_host_add",{**args,"workspace":"beta"})
        with mock.patch.object(self.broker,"ssh_start",return_value={"state":"queued_approval"}) as start:
            self.scope.call("ssh_run_start",{"alias":"host","argv":["/bin/echo","hello"]})
            start.assert_called_once_with("alpha","host",["/bin/echo","hello"],120)
            with self.assertRaises(ValueError):self.scope.call("ssh_run_start",{"alias":"host","argv":["/bin/echo"],"options":["ProxyCommand=evil"]})

    def test_mcp_protocol_error_is_not_job_data(self):
        req = {"jsonrpc": "2.0", "id": 5, "method": "tools/call",
               "params": {"name": "run_status", "arguments": {"id": "b"*32}}}
        result = MCP.dispatch(self.scope, req)["result"]
        self.assertTrue(result["isError"])
        self.assertEqual(result["content"][0]["text"], "Unknown job")
        self.assertNotIn("beta", json.dumps(result))

class ClientArgumentsTests(unittest.TestCase):
    def test_session_config_does_not_edit_global_or_skip_permissions(self):
        codex = LAUNCHER.codex_flags("alpha")
        self.assertEqual(codex[-1], "mcp_servers.cell.enabled=true")
        self.assertIn("mcp_servers.cell.args=[\"alpha\"]", codex)
        claude = LAUNCHER.claude_flags("alpha")
        self.assertEqual(claude[0], "--mcp-config")
        config = json.loads(claude[1])
        self.assertEqual(config["mcpServers"]["cell"]["args"], ["alpha"])
        self.assertEqual(claude[-1], "--strict-mcp-config")
        self.assertFalse(any("dangerously" in s for s in codex + claude))

    def test_policy_flags_are_append_only_and_preserve_user_rules(self):
        existing = "Existing developer instruction. Preserve exactly."
        codex = LAUNCHER.policy_flags("codex", existing)
        self.assertEqual(codex[0], "-c")
        policy = json.loads(codex[1].split("=", 1)[1])
        self.assertTrue(policy.startswith(existing + "\n\n"))
        self.assertIn("CELL_EXECUTION_POLICY_V1", policy)
        self.assertEqual(policy.count("CELL_EXECUTION_POLICY_V1"), 1)
        self.assertEqual(LAUNCHER.combined_policy(policy), policy)
        claude = LAUNCHER.policy_flags("claude")
        self.assertEqual(claude[0], "--append-system-prompt")
        self.assertIn("CELL_EXECUTION_POLICY_V1", claude[1])
        self.assertFalse(any("dangerously" in flag for flag in codex + claude))
        self.assertIn("Never bypass", policy)

    def test_workspace_validation_rejects_traversal_and_symlink(self):
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(LAUNCHER, "DATA_ROOT", pathlib.Path(directory)):
            base = LAUNCHER.DATA_ROOT / "workspaces"
            base.mkdir(mode=0o700)
            (base / "ok").mkdir(mode=0o700)
            (LAUNCHER.DATA_ROOT / "other").mkdir()
            (base / "bad").symlink_to(LAUNCHER.DATA_ROOT / "other")
            self.assertEqual(LAUNCHER.workspace("ok"), (base / "ok").resolve())
            for name in ["../other", "bad", "missing", ".", "a/b", "Upper"]:
                with self.assertRaises(ValueError):
                    LAUNCHER.workspace(name)
            base.chmod(0o777)
            with self.assertRaisesRegex(ValueError, "mode 0700"):
                LAUNCHER.workspace("ok")

    def test_real_stdio_handshake_and_workspace_info(self):
        # Fresh unique managed workspace; workspace_info is read-only and no job is requested.
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ, {"HOME":directory}):
            broker = MCP.load_broker()
            broker.setup()
            folder = pathlib.Path(tempfile.mkdtemp(prefix="integration-check-", dir=broker.WORKSPACES))
            self.assertIn("run_start", LAUNCHER.probe(folder.name))

if __name__ == "__main__":
    unittest.main()
