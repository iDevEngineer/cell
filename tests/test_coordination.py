"""Only synthetic commands; native approval and notification mocked explicitly."""
import fcntl
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("cell_coordination", str(ROOT/"bin/cell"))
spec = importlib.util.spec_from_loader(loader.name, loader)
cell = importlib.util.module_from_spec(spec)
loader.exec_module(cell)


class CoordinationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        cfg = patch.multiple(cell, STATE=root/"state", JOBS=root/"state/jobs", WORKSPACES=root/"workspaces")
        cfg.start(); self.addCleanup(cfg.stop)
        self.a = cell.workspace("alpha",True)
        self.b = cell.workspace("beta",True)
        notify = patch.object(cell,"notify_approval")
        self.notification = notify.start(); self.addCleanup(notify.stop)

    def request(self, name, argv):
        with patch.object(cell.subprocess,"Popen") as launch:
            # Intentionally don't spawn an uncontrolled approval worker in tests.
            with patch.object(cell,"validate",return_value=cell.workspace(name)):
                job = cell.start(name,argv,15)["id"]
        launch.assert_called_once()
        return job

    def wait_for(self, condition, limit=5):
        stop = time.monotonic()+limit
        while time.monotonic()<stop:
            value=condition()
            if value: return value
            time.sleep(.04)
        self.fail("Timed out waiting for desired test state")

    def snapshot(self, job):
        return cell.get_status(job)

    def test_parallel_independent_workspaces_live_progress_failure_cancel_and_queue(self):
        a=self.request("alpha",["/bin/zsh","-f","-c","echo alpha; echo alpha > own.txt; sleep 3; exit 7"])
        b=self.request("beta",["/bin/zsh","-f","-c","echo beta; echo beta > own.txt; sleep 12"])
        c=self.request("alpha",["/bin/echo","never-run"])
        gate=threading.Event()
        first=threading.Event()

        def simulated_approval(cwd, argv, timeout, cancelled):
            if cwd==self.a:
                first.set()
                gate.wait(4)
            return not cancelled()

        ta=threading.Thread(target=cell.worker,args=(a,))
        tb=threading.Thread(target=cell.worker,args=(b,))
        tc=threading.Thread(target=cell.worker,args=(c,))
        with patch.object(cell,"approved",side_effect=simulated_approval):
            try:
                ta.start()
                self.assertTrue(first.wait(4))
                tb.start();tc.start()
                self.wait_for(lambda: self.snapshot(a)["state"]=="awaiting_approval")
                self.assertEqual(self.snapshot(b)["state"],"queued_approval")
                self.assertEqual(self.snapshot(c)["state"],"queued_approval")
                self.assertEqual(self.notification.call_count,1)
                self.assertEqual(cell.dashboard(a)["workspaces"][0]["activity"],"0 running · 1 approval · 1 queued")
                cell.cancel(c)
                self.wait_for(lambda: self.snapshot(c)["state"]=="cancelled")
                gate.set()
                self.wait_for(lambda: self.snapshot(a)["state"]==self.snapshot(b)["state"]=="running")
                self.wait_for(lambda: all(self.snapshot(j).get("elapsed_ms",0)>0
                                          and self.snapshot(j).get("bytes",{}).get("stdout",0)>0
                                          for j in (a,b)))
                self.assertIn("alpha",self.snapshot(a)["stdout"])
                self.assertIn("beta",self.snapshot(b)["stdout"])
                self.assertNotIn("beta",self.snapshot(a)["stdout"])
                self.assertGreater(self.snapshot(b)["bytes"]["stdout"],0)
                self.assertEqual((self.a/"own.txt").read_text().strip(),"alpha")
                self.assertEqual((self.b/"own.txt").read_text().strip(),"beta")
                self.assertEqual(self.notification.call_count,2)
                cell.cancel(b)
                self.wait_for(lambda: self.snapshot(a)["state"]=="failed")
                self.wait_for(lambda: self.snapshot(b)["state"]=="cancelled")
                self.assertEqual(self.snapshot(a)["exit_code"],7)
                self.assertEqual(self.snapshot(c)["stdout"],"")
            finally:
                gate.set()
                for job in [a,b,c]: cell.cancel(job)
                for t in [ta,tb,tc]:
                    if t.ident is not None:t.join(15)

    def test_expired_queue_never_notifies_or_executes(self):
        job=self.request("alpha",["/bin/echo","never-run"])
        fd=os.open(cell.STATE/"approval.lock",os.O_CREAT|os.O_RDWR,0o600)
        fcntl.flock(fd,fcntl.LOCK_EX)
        try:
            with patch.object(cell,"APPROVAL_QUEUE_LIMIT",.1), patch.object(cell,"approved") as approval:
                cell.worker(job)
                approval.assert_not_called()
                self.notification.assert_not_called()
                self.assertEqual(self.snapshot(job)["state"],"denied")
        finally:
            os.close(fd)

    def test_active_index_migrates_old_jobs_and_bounds_history_reads(self):
        # A very old pending job must survive newer completed history.
        old = "a"*32
        for job,state in [(old,"awaiting_approval")]+[(f"{i:032x}","completed") for i in range(130)]:
            p=cell.JOBS/job
            p.mkdir()
            cell.write_json(p/"request.json",{"id":job,"workspace":"alpha","argv":["/bin/true"]})
            cell.write_json(p/"status.json",{"state":state,"updated":cell.iso()})
        os.utime(cell.JOBS/old,(1,1))
        cell.dashboard(old)
        self.assertTrue((cell.STATE/"active-jobs"/old).exists())
        with patch.object(cell,"read_record",wraps=cell.read_record) as reads:
            data=cell.dashboard(old)
            self.assertEqual(data["jobs"][0]["id"],old)
            self.assertEqual(data["selected"],old)
            self.assertLessEqual(reads.call_count,100)
        # An old worker that terminates after migration is pruned on refresh.
        cell.write_json(cell.JOBS/old/"status.json",{"state":"denied","updated":cell.iso()})
        cell.dashboard()
        self.assertFalse((cell.STATE/"active-jobs"/old).exists())
        fresh=self.request("beta",["/bin/true"])
        self.assertTrue((cell.STATE/"active-jobs"/fresh).exists())
        with patch.object(cell,"approved",return_value=False):
            cell.worker(fresh)
        self.assertFalse((cell.STATE/"active-jobs"/fresh).exists())

    def test_dashboard_live_session_safe_empty_fallback(self):
        stage=Path(self.tmp.name)
        (stage/"scripts").mkdir()
        (stage/"scripts/agent-session").touch()
        source='[{"workspace":"alpha","client":"codex","state":"running","attached":true},{"workspace":"../evil","client":"codex","state":"running","attached":true}]'
        with patch.object(cell,"ROOT",stage), patch.object(cell.subprocess,"run",return_value=Mock(stdout=source)):
            self.assertEqual(cell.dashboard()["sessions"],[{"workspace":"alpha","client":"codex","id":"codex-alpha","state":"running","attached":True}])
        self.assertEqual(cell.dashboard()["sessions"],[])
