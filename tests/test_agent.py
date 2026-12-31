import importlib.machinery, importlib.util, pathlib, tempfile, unittest, os, subprocess, json, time, socket, threading
from unittest.mock import patch
ROOT = pathlib.Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("cell", str(ROOT/"bin"/"cell"))
spec = importlib.util.spec_from_loader(loader.name, loader)
cell = importlib.util.module_from_spec(spec); loader.exec_module(cell)

class AgentTests(unittest.TestCase):
    def setUp(self):
        alert = patch.object(cell, "notify_approval")
        alert.start(); self.addCleanup(alert.stop)
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.root = pathlib.Path(self.tmp.name)
        self.cwd = self.root/"workspace"; self.cwd.mkdir()
        self.logs = self.root/"logs"; self.logs.mkdir()
        self.outside = self.root/"outside.txt"; self.outside.write_text("PRIVATE-SENTINEL")
    def tearDown(self): self.tmp.cleanup()
    def run_cmd(self, argv, timeout=5, cancel=lambda:False):
        result = cell.run_sandboxed(self.cwd, argv, timeout, self.logs, cancelled=cancel)
        return result, (self.logs/"stdout.log").read_text(), (self.logs/"stderr.log").read_text()
    def test_basic_and_stderr(self):
        result, out, err = self.run_cmd(["/bin/zsh","-f","-c","echo OK; echo ERROR >&2; exit 7"])
        self.assertEqual((result["exit_code"],out,err),(7,"OK\n","ERROR\n"))
    def test_workspace_write(self):
        result,_,_ = self.run_cmd(["/bin/zsh","-f","-c","echo data > inside.txt"])
        self.assertEqual(result["exit_code"],0)
        self.assertEqual((self.cwd/"inside.txt").read_text(),"data\n")
    def test_read_write_outside_denied(self):
        result,out,_ = self.run_cmd(["/bin/cat", str(self.outside)])
        self.assertNotEqual(result["exit_code"],0); self.assertNotIn("PRIVATE-SENTINEL",out)
        result,_,_ = self.run_cmd(["/bin/zsh","-f","-c","echo changed > "+str(self.outside)])
        self.assertNotEqual(result["exit_code"],0); self.assertEqual(self.outside.read_text(),"PRIVATE-SENTINEL")
    def test_symlink_and_volume_alias_denied(self):
        (self.cwd/"escape").symlink_to(self.outside)
        for path in (self.cwd/"escape", pathlib.Path("/System/Volumes/Data") / str(self.outside).lstrip("/")):
            result,out,_ = self.run_cmd(["/bin/cat", str(path)])
            self.assertNotEqual(result["exit_code"],0); self.assertNotIn("PRIVATE-SENTINEL",out)
    def test_network_denied(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0)); listener.listen()
            addr = listener.getsockname()
            listener.settimeout(.25)
            result,_,err = self.run_cmd(["/usr/bin/curl","--max-time","1",f"http://127.0.0.1:{addr[1]}"])
            self.assertNotEqual(result["exit_code"],0)
            with self.assertRaises(socket.timeout): listener.accept()
    def test_clean_env(self):
        os.environ["CELL_TEST_SECRET"]="not-for-child"
        result,out,_ = self.run_cmd(["/usr/bin/env"])
        self.assertEqual(result["exit_code"],0)
        self.assertNotIn("CELL_TEST_SECRET",out)
        self.assertIn("HOME="+str(self.cwd),out)
    def test_timeout(self):
        result,_,_ = self.run_cmd(["/bin/sleep","4"],timeout=1)
        self.assertEqual(result["state"],"timed_out")
        self.assertLess(result["elapsed_ms"],3000)
    def test_cancel(self):
        start = time.monotonic()
        result,_,_ = self.run_cmd(["/bin/sleep","4"],cancel=lambda:time.monotonic()-start>.3)
        self.assertEqual(result["state"],"cancelled")
    def test_structured_argv(self):
        result,out,_ = self.run_cmd(["/bin/echo","hello; touch SHOULD_NOT_EXIST"])
        self.assertEqual(result["exit_code"],0)
        self.assertEqual(out,"hello; touch SHOULD_NOT_EXIST\n")
        self.assertFalse((self.cwd/"SHOULD_NOT_EXIST").exists())
    def test_blood_policy_rejects_path(self):
        r = subprocess.run([str(cell.POLICY),"../outside","/bin/echo"],capture_output=True,text=True,check=True)
        self.assertFalse(json.loads(r.stdout)["allowed"])
    def test_friendly_local_approval_displays_exact_command_and_scope(self):
        argv=["/bin/echo", "literal; not a shell", "line\nbreak"]
        with patch.object(cell,"approved_message",return_value=False) as dialog:
            self.assertFalse(cell.approved(self.cwd,argv,12))
        msg=dialog.call_args.args[0]
        for required in ("An AI agent would like", str(self.cwd), json.dumps(argv,ensure_ascii=True),
                         "cannot access the network", "12 seconds", "only this command", "saved locally"):
            self.assertIn(required,msg)

    def test_native_permission_requires_explicit_positive_choice(self):
        # The message remains data, never interpolated into AppleScript.
        for rc,result,allowed in [(0,"APPROVED\n",True),(0,"DENIED\n",False),
                                  (1,"APPROVED\n",False),(0,"",False)]:
            with patch.object(cell.subprocess,"Popen") as launch:
                child=launch.return_value
                child.returncode=rc
                child.communicate.return_value=(result,"")
                child.poll.return_value=rc
                self.assertEqual(cell.approved_message('literal "request"',action_label="Run once"),allowed)
                args=launch.call_args.args[0]
                self.assertEqual(args[-2:],['literal "request"',"Run once"])
                script=args[2]
                self.assertIn('default button "Don\'t allow"',script)
                self.assertIn('cancel button "Don\'t allow"',script)
                self.assertIn("gave up of choice is false",script)
                self.assertIn("giving up after 120",script)

    def test_recurring_dialog_choice_must_be_explicit(self):
        for rc,result,recurring,expected in [(0,"ALWAYS\n",True,"always"),(0,"ALWAYS\n",False,False),
                                            (1,"ALWAYS\n",True,False),(0,"DENIED\n",True,False),
                                            (0,"APPROVED\n",True,True)]:
            with patch.object(cell.subprocess,"Popen") as launch:
                child=launch.return_value;child.returncode=rc
                child.communicate.return_value=(result,"");child.poll.return_value=rc
                self.assertEqual(cell.approved_message("request",recurring=recurring),expected)
                script=launch.call_args.args[0][2]
                self.assertEqual('buttons {"Don\'t allow", "Always allow", allowLabel}' in script,recurring)
                self.assertIn('default button "Don\'t allow"',script)

    def test_approval_prevents_dispatch(self):
        w, state, jobs = self.root/"w", self.root/"state", self.root/"state"/"jobs"
        with patch.multiple(cell, WORKSPACES=w, STATE=state, JOBS=jobs):
            cell.workspace("demo",True)
            with patch.object(cell.subprocess,"Popen") as launch:
                # Patched policy result only during request creation; worker policy is real.
                with patch.object(cell,"validate", return_value=w/"demo"):
                    req = cell.start("demo",["/bin/echo","approved"],5)
                self.assertEqual(launch.call_count,1)
            jid = req["id"]
            with patch.object(cell,"approved",return_value=False), patch.object(cell,"run_sandboxed") as run:
                cell.worker(jid)
                run.assert_not_called()
                self.assertEqual(cell.get_status(jid)["state"],"denied")
            # A second worker cannot replay a denied or completed request.
            with patch.object(cell,"approved",return_value=True), patch.object(cell,"run_sandboxed") as run:
                cell.worker(jid)
                run.assert_not_called()
    def test_approved_path_and_progress(self):
        w, state, jobs = self.root/"w", self.root/"state", self.root/"state"/"jobs"
        with patch.multiple(cell, WORKSPACES=w, STATE=state, JOBS=jobs):
            cell.workspace("demo",True)
            with patch.object(cell.subprocess,"Popen"):
                with patch.object(cell,"validate",return_value=w/"demo"):
                    req=cell.start("demo",["/bin/echo","approved"],5)
            with patch.object(cell,"approved",return_value=True):
                cell.worker(req["id"])
            result=cell.get_status(req["id"])
            self.assertEqual(result["state"],"completed")
            self.assertEqual(result["stdout"],"approved\n")
            self.assertEqual(result["exit_code"],0)
    def test_output_bound(self):
        result,out,_ = self.run_cmd(["/bin/zsh","-f","-c","/usr/bin/yes x | /usr/bin/head -c 1200000"])
        self.assertEqual(len(out),cell.MAX_OUTPUT)
        self.assertTrue(result["truncated"])

if __name__ == "__main__": unittest.main()
