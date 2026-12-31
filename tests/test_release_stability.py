"""Bounded process-level fault injection for Cell's release-quality pass.

No live user state, real approval UI, provider requests or external SSH hosts.
The only affirmative consent here is an explicit in-process synthetic fixture.
"""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("cell_release_stability", str(ROOT / "bin/cell"))
spec = importlib.util.spec_from_loader(loader.name, loader)
cell = importlib.util.module_from_spec(spec)
loader.exec_module(cell)

# Import the actual broker into a fresh isolated worker process. Its only
# substituted behavior is the native dialog (never shown during testing).
# The parent's real launch descriptor is transferred by the same pass_fds path.
FIXTURE = r"""
import importlib.machinery, importlib.util, pathlib, sys, time
path, root, job, lease, mode = sys.argv[1:]
loader = importlib.machinery.SourceFileLoader("fixture_broker", path)
spec = importlib.util.spec_from_loader(loader.name, loader)
cell = importlib.util.module_from_spec(spec)
loader.exec_module(cell)
root = pathlib.Path(root)
cell.STATE = root/"state"; cell.JOBS = cell.STATE/"jobs"
cell.WORKSPACES = root/"workspaces"; cell.SSH_HOME = root/"synthetic-home"
cell.notify_approval = lambda name: None
def approve(cwd, argv, timeout, cancelled):
    if mode == "wait":
        (root/"approval-entered").write_text("entered")
        while not cancelled(): time.sleep(.05)
        return False
    return True
cell.approved = approve
cell.worker(job, int(lease))
"""


class ReleaseStabilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="cell-release-stability-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.fixture = patch.multiple(cell, STATE=self.root/"state", JOBS=self.root/"state/jobs",
                                      WORKSPACES=self.root/"workspaces", SSH_HOME=self.root/"synthetic-home")
        self.fixture.start(); self.addCleanup(self.fixture.stop)
        self.workspace = cell.workspace("alpha", True)
        self.processes = []
        self.addCleanup(self.stop_processes)
        self.alert = patch.object(cell, "notify_approval")
        self.alert.start(); self.addCleanup(self.alert.stop)

    def stop_processes(self):
        for proc in self.processes:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=3)
        # Guardian detects the worker pipe closing even on SIGKILL.
        time.sleep(.15)

    def wait_for(self, predicate, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            value = predicate()
            if value:
                return value
            time.sleep(.04)
        self.fail("Timed out waiting for isolated fixture state")

    def launch(self, argv, mode="run", timeout=10):
        real = subprocess.Popen
        def synthetic_worker(command, **kwargs):
            # No native approval is shown. Preserve the actual job lease
            # passed by submit_job and launch the broker in its own session.
            if len(command) != 6 or command[2] != "_worker":
                return real(command, **kwargs)
            jid = command[3]
            fd = command[5]
            proc = real([sys.executable, "-c", FIXTURE, str(ROOT/"bin/cell"),
                         str(self.root), jid, fd, mode], **kwargs)
            self.processes.append(proc)
            return proc
        with patch.object(cell.subprocess, "Popen", side_effect=synthetic_worker):
            job = cell.start("alpha", argv, timeout)["id"]
        return job, self.processes[-1]

    def test_real_transfer_prevents_false_crash_and_replay(self):
        job, proc = self.launch(["/bin/echo", "approved-once"])
        final = self.wait_for(lambda: (r if (r := cell.get_status(job))["state"] in cell.TERMINAL else None))
        self.assertEqual(final["state"], "completed", final)
        self.assertEqual(final["stdout"], "approved-once\n")
        self.assertEqual(proc.wait(timeout=2), 0)
        with patch.object(cell, "approved") as approval, patch.object(cell, "run_sandboxed") as execute:
            cell.worker(job)
            approval.assert_not_called(); execute.assert_not_called()

    def test_crashed_awaiting_approval_fails_closed_no_replay(self):
        target = self.workspace/"never-created.txt"
        job, proc = self.launch(["/bin/zsh", "-f", "-c", "echo bad > never-created.txt"], "wait")
        self.wait_for(lambda: (self.root/"approval-entered").exists())
        self.assertEqual(cell.get_status(job)["state"], "awaiting_approval")
        # A duplicate invocation while the worker's lock is live cannot take
        # over the request or display another approval.
        with patch.object(cell, "approved") as approval, patch.object(cell, "run_sandboxed") as execute:
            cell.worker(job)
            approval.assert_not_called(); execute.assert_not_called()
        proc.kill(); proc.wait(timeout=3)
        # Dashboard refresh reconciles the job and removes its active marker.
        row = next(j for j in cell.dashboard(job)["jobs"] if j["id"] == job)
        self.assertFalse(row["active"])
        final = cell.get_status(job)
        self.assertEqual(final["state"], "failed")
        self.assertTrue(final["interrupted"])
        self.assertFalse(final.get("completion_unknown", False))
        self.assertFalse(target.exists())
        with patch.object(cell, "approved") as approval, patch.object(cell, "run_sandboxed") as execute:
            cell.worker(job)
            approval.assert_not_called(); execute.assert_not_called()

    def test_crashed_running_worker_stops_guarded_local_command(self):
        heartbeat = self.workspace/"heartbeat.txt"
        job, proc = self.launch(["/bin/zsh", "-f", "-c",
                                 "while :; do echo tick >> heartbeat.txt; /bin/sleep 0.08; done"])
        self.wait_for(lambda: heartbeat.exists() and heartbeat.stat().st_size >= 15)
        self.assertEqual(cell.get_status(job)["state"], "running")
        proc.kill(); proc.wait(timeout=3)
        final = cell.get_status(job)
        self.assertEqual(final["state"], "failed", final)
        self.assertTrue(final["completion_unknown"])
        self.assertTrue(final["interrupted"])
        # Verify the command itself stopped, not just its status. Allow one
        # watchdog polling interval before testing that writes have ceased.
        time.sleep(.4)
        size = heartbeat.stat().st_size
        time.sleep(.4)
        self.assertEqual(heartbeat.stat().st_size, size)
        self.assertFalse((cell.STATE/"active-jobs"/job).exists())
        with patch.object(cell, "approved") as approval, patch.object(cell, "run_sandboxed") as execute:
            cell.worker(job)
            approval.assert_not_called(); execute.assert_not_called()

    def test_no_worker_after_submit_is_not_stuck_in_queue(self):
        argv = ["/bin/echo", "never"]
        cwd = cell.validate("alpha", argv, 3)
        with patch.object(cell.subprocess, "Popen"):
            job = cell.submit_job("alpha", cwd, argv, 3)["id"]
        result = cell.get_status(job)
        self.assertEqual(result["state"], "failed")
        self.assertTrue(result["interrupted"])
        self.assertFalse((cell.STATE/"active-jobs"/job).exists())

    def test_crashed_remote_running_request_reports_uncertain_completion(self):
        # No SSH endpoint or local identity needed: inject the final durable
        # state of an already dispatched fixture, not a network operation.
        ident = "a"*32
        p = cell.JOBS/ident
        p.mkdir(mode=0o700)
        cell.write_json(p/"request.json", {"id":ident, "workspace":"alpha",
                                          "kind":"ssh_run", "worker_lease":1,
                                          "argv":["/bin/echo","fixture"]})
        cell.write_json(p/"status.json", {"state":"running", "updated":cell.iso()})
        result = cell.get_status(ident)
        self.assertEqual(result["state"], "failed")
        self.assertTrue(result["remote_completion_unknown"])
        self.assertTrue(result["completion_unknown"])

    def test_cancelled_prelaunch_never_creates_process(self):
        logs = self.root/"logs"; logs.mkdir()
        with patch.object(cell.subprocess, "Popen") as launch:
            r = cell.capture_process(self.workspace, ["/bin/echo"], {},
                                     3, logs, cancelled=lambda: True)
            launch.assert_not_called()
        self.assertEqual(r["state"], "cancelled")
        self.assertIsNone(r["exit_code"])

    def test_unsafe_storage_roots_reject_job_access_and_dispatch(self):
        cell.setup()
        for root in (cell.STATE, cell.JOBS, cell.WORKSPACES):
            for mode in (0o770, 0o755, 0o777):
                with self.subTest(root=root.name, mode=oct(mode)):
                    root.chmod(mode)
                    try:
                        with patch.object(cell.subprocess, "Popen") as launch:
                            with self.assertRaisesRegex(ValueError, "mode 0700"):
                                cell.start("alpha", ["/bin/echo", "unsafe"], 3)
                            launch.assert_not_called()
                        with self.assertRaisesRegex(ValueError, "mode 0700"):
                            cell.get_status("a"*32)
                    finally:
                        root.chmod(0o700)
        cell.setup()
        self.assertEqual(cell.workspace("alpha"), self.workspace)

    def test_guardian_ignores_workspace_python_user_site(self):
        env = cell.command_environment(self.workspace)
        user_site = Path(subprocess.check_output(
            [sys.executable, "-c", "import site; print(site.getusersitepackages())"],
            env=env, cwd=self.workspace, text=True).strip())
        self.assertTrue(user_site.is_relative_to(self.workspace), user_site)
        user_site.mkdir(parents=True)
        marker = self.workspace/"user-site-ran"
        (user_site/"usercustomize.py").write_text(
            "from pathlib import Path; Path('user-site-ran').write_text('fixture')\n")
        # Prove this synthetic interpreter hook would normally execute.
        subprocess.run([sys.executable, "-c", "pass"], cwd=self.workspace, env=env, check=True)
        self.assertTrue(marker.exists())
        marker.unlink()
        logs = self.root/"logs"; logs.mkdir()
        result = cell.capture_process(self.workspace, ["/bin/echo", "test"], env, 3, logs)
        self.assertEqual(result["state"], "completed", result)
        self.assertFalse(marker.exists())

    def test_concurrent_worker_stress_isolated_output_and_final_status(self):
        names = ["alpha", "beta", "gamma", "delta"]
        for name in names:
            cell.workspace(name, True)
        jobs = {}
        for i in range(12):
            name = names[i % len(names)]
            argv = ["/bin/zsh", "-f", "-c",
                    f"echo {i} > stress-{i}.txt; /usr/bin/yes {i} | /usr/bin/head -c 65536; /bin/sleep 0.1"]
            cwd = cell.validate(name, argv, 8)
            with patch.object(cell.subprocess, "Popen"):
                job = cell.submit_job(name, cwd, argv, 8)["id"]
            jobs[job] = (name, i)
        threads = [threading.Thread(target=cell.worker, args=(job,)) for job in jobs]
        with patch.object(cell, "approved", return_value=True):
            try:
                for thread in threads:
                    thread.start()
                self.wait_for(lambda: all((cell.JOBS/job/"worker.lock").exists() for job in jobs))
                def complete():
                    statuses = [cell.get_status(job) for job in jobs]
                    return statuses if all(r["state"] in cell.TERMINAL for r in statuses) else None
                final = self.wait_for(complete, timeout=15)
            finally:
                for thread in threads:
                    thread.join(timeout=10)
        self.assertTrue(all(not t.is_alive() for t in threads))
        for result in final:
            name, i = jobs[result["id"]]
            self.assertEqual(result["state"], "completed", result)
            self.assertEqual(result["exit_code"], 0)
            self.assertEqual(result["bytes"]["stdout"], 65536)
            self.assertFalse(result["truncated"])
            self.assertTrue(result["stdout"].startswith(f"{i}\n"))
            self.assertEqual((cell.WORKSPACES/name/f"stress-{i}.txt").read_text().strip(), str(i))
            for other in names:
                if other != name:
                    self.assertFalse((cell.WORKSPACES/other/f"stress-{i}.txt").exists())
        self.assertFalse(any(p.name != ".ready" for p in cell.active_index().iterdir()))


if __name__ == "__main__":
    unittest.main()
