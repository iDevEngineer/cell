"""Actual PTY integration with isolated, inert agent launchers; no model calls."""
import argparse
import json
import shlex
import sys
import os
import pathlib
import pty
import select
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
TMUX="/opt/homebrew/bin/tmux"
NATIVE = None

@unittest.skipUnless(os.path.isfile(TMUX),"Homebrew tmux required")
class SessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="cell-live-", dir="/tmp")
        self.root=pathlib.Path(self.tmp.name)
        self.script=self.root/"scripts/agent-session"
        self.script.parent.mkdir()
        for name in ("agent-session","agent-session.conf"):
            shutil.copy2(ROOT/"scripts"/name,self.script.parent/name)
        (self.root/"bin").mkdir()
        shutil.copy2(ROOT/"bin/cell_paths.py",self.root/"bin/cell_paths.py")
        pointer=self.root/".config/cell/agent-data-root"
        pointer.parent.mkdir(parents=True, mode=0o700)
        pointer.write_text(str(self.root.resolve())+"\n"); pointer.chmod(0o600)
        fake=self.script.parent/"integrate-agent"
        fake.write_text("""#!/usr/bin/python3
import os, pathlib, sys, time, json
with open("capabilities", "w") as cap:
    cap.write(json.dumps({"TERM":os.environ.get("TERM"),"secret_present":any(k in os.environ for k in ("CODEX_HOME","CLAUDE_CONFIG_DIR","OPENAI_API_KEY","SSH_AUTH_SOCK"))}))
with open("start", "a") as f:
    f.write(f"{os.getpid()} {sys.argv[1]} {sys.argv[2]} {os.getcwd()}\\n")
print("READY", flush=True)
for line in sys.stdin:
    with open("input", "a") as f:
        f.write(line)
    if line.strip()=="quit":
        break
    print("ECHO:"+line,flush=True)
""")
        fake.chmod(0o700)
        (self.root/"workspaces").mkdir(mode=0o700)
        for name in ("one","two"):
            (self.root/"workspaces"/name).mkdir(mode=0o700)
        self.children=[]
        self.sock=self.root/".agent-session/server"
        self.env=dict(os.environ, TERM="xterm-256color")
        self.env.pop("TMUX",None)
        # No inherited credentials or real home state.
        self.env={"TERM":"xterm-256color","PATH":"/usr/bin:/bin","HOME":str(self.root),
                  "CODEX_HOME":"fake-profile", "CLAUDE_CONFIG_DIR":"fake-profile",
                  "OPENAI_API_KEY":"not-a-real-key","SSH_AUTH_SOCK":"fake-socket"}
    def tearDown(self):
        if self.sock.exists() and self.sock.is_socket():
            subprocess.run([TMUX,"-S",str(self.sock),"kill-server"],
                           env=self.env,capture_output=True,timeout=3)
        for pid,fd in self.children:
            try:
                os.kill(pid,signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                os.waitpid(pid,0)
            except ChildProcessError:
                pass
            os.close(fd)
        self.tmp.cleanup()
    def attach(self,client,name,action="attach"):
        pid,fd=pty.fork()
        if pid==0:
            os.execve(str(self.script),[str(self.script),action,client,name],self.env)
        self.children.append((pid,fd))
        return pid,fd
    def gui_attach(self,client,name):
        config=self.root/"gui.toml"
        config.write_text("font_size = 14.0\nshell_integration = false\nconfirm_close = false\n")
        env=dict(self.env, SHELL="/bin/sh", XDG_CONFIG_HOME=str(self.root/"xdg"), CELL_NO_RESTORE="1")
        args=[str(NATIVE),"--config",str(config),"--cmd",shlex.join(["exec",str(self.script),"attach",client,name]), "--dir",str(self.root/"workspaces"/name)]
        proc=subprocess.Popen(args,env=env,start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.addCleanup(self.kill_gui,proc)
        return proc
    @staticmethod
    def kill_gui(proc):
        if proc.poll() is None:
            os.killpg(proc.pid,signal.SIGTERM)
            try: proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL); proc.wait()
    def run_script(self,*args):
        return subprocess.run([str(self.script),*args],env=self.env,capture_output=True,text=True,timeout=5)
    def live(self):
        r=self.run_script("list")
        self.assertEqual(r.returncode,0,r.stderr)
        return json.loads(r.stdout)
    def eventually(self,condition):
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            for pid,fd in self.children:
                # Drain attached stdout without retaining it.
                try:
                    if select.select([fd],[],[],0)[0]: os.read(fd,4096)
                except OSError: pass
            if condition(): return
            time.sleep(.05)
        self.fail("Timed out waiting for PTY state")
    def test_survives_client_death_and_reattaches_same_process(self):
        self.assertEqual(self.live(),[])
        pid,fd=self.attach("codex","one")
        start=self.root/"workspaces/one/start"
        self.eventually(lambda:start.exists() and bool(self.live()) and self.live()[0]["attached"])
        first=start.read_text()
        self.assertIn("codex one",first)
        capabilities=json.loads((self.root/"workspaces/one/capabilities").read_text())
        self.assertEqual(capabilities,{"TERM":"tmux-256color","secret_present":False})
        agent_pid=int(first.split()[0])
        os.write(fd,b"sent-once\n")
        received=self.root/"workspaces/one/input"
        self.eventually(lambda:received.exists() and received.read_text()=="sent-once\n")
        # GUI worker closes the local (tmux attach client) PTY, not server/agent.
        os.kill(pid,signal.SIGKILL)
        self.eventually(lambda:bool(self.live()) and not self.live()[0]["attached"])
        os.kill(agent_pid,0)
        other,other_fd=self.attach("claude","two")
        self.eventually(lambda:len(self.live())==2)
        second_pid,fd2=self.attach("codex","one")
        self.eventually(lambda:any(x["client"]=="codex" and x["attached"] for x in self.live()))
        os.write(fd2,b"after-reconnect\n")
        self.eventually(lambda:received.read_text()=="sent-once\nafter-reconnect\n")
        self.assertEqual(start.read_text(),first,"No replacement process")
        # A third attach explicitly takes over the current client.
        _,fd3=self.attach("codex","one")
        def old_client_exited():
            try:
                done=os.waitpid(second_pid,os.WNOHANG)[0] == second_pid
                if done:
                    self.children.remove((second_pid,fd2))
                    os.close(fd2)
                return done
            except ChildProcessError:
                return True
        self.eventually(old_client_exited)
        os.write(fd3,b"takeover\n")
        self.eventually(lambda:received.read_text()=="sent-once\nafter-reconnect\ntakeover\n")
        self.assertEqual(start.read_text(),first)
        self.assertEqual(self.run_script("detach","codex","one").returncode,0)
        self.eventually(lambda:any(x["client"]=="codex" and not x["attached"] for x in self.live()))
        self.assertEqual((self.sock.parent.stat().st_mode&0o777),0o700)
        self.assertEqual((self.sock.stat().st_mode&0o077),0)
        os.write(other_fd,b"quit\n")
        self.eventually(lambda:len(self.live())==1)
        self.assertEqual(self.live()[0]["workspace"],"one")
    def test_headless_start_no_client_and_attach_existing_same_pid(self):
        # Launch from a genuinely noninteractive subprocess, not from a PTY.
        self.assertEqual(self.live(), [])
        r=self.run_script("start","codex","one")
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(json.loads(r.stdout)["state"],"created")
        start=self.root/"workspaces/one/start"
        self.eventually(lambda:start.exists() and len(self.live())==1)
        first=start.read_text()
        self.assertFalse(self.live()[0]["attached"])
        self.assertEqual(json.loads(self.run_script("start","codex","one").stdout)["state"],"already_running")
        self.eventually(lambda:start.read_text()==first)
        r2=self.run_script("start","claude","two")
        self.assertEqual(r2.returncode,0,r2.stderr)
        self.eventually(lambda:len(self.live())==2 and all(not x["attached"] for x in self.live()))
        self.assertNotEqual(self.run_script("attach-existing","claude","one").returncode,0)
        self.assertEqual(len(self.live()),2,"Missing attach must not create")
        self.assertNotEqual(self.run_script("start","codex","../escape").returncode,0)
        _,fd=self.attach("codex","one",action="attach-existing")
        self.eventually(lambda:any(x["id"]=="codex-one" and x["attached"] for x in self.live()))
        self.assertEqual(json.loads(self.run_script("start","codex","one").stdout)["state"],"already_running")
        self.assertTrue(any(x["id"]=="codex-one" and x["attached"] for x in self.live()))
        os.write(fd,b"headless-reconnect\n")
        received=self.root/"workspaces/one/input"
        self.eventually(lambda:received.exists() and received.read_text()=="headless-reconnect\n")
        self.assertEqual(start.read_text(),first)
        os.kill(int(first.split()[0]),0)
        os.write(fd,b"quit\n")
        self.eventually(lambda:len(self.live())==1 and self.live()[0]["workspace"]=="two")

    def test_native_gui_restart(self):
        if NATIVE is None: self.skipTest("Pass --native <isolated binary> to test GUI restart")
        proc=self.gui_attach("claude","one")
        start=self.root/"workspaces/one/start"
        self.eventually(lambda:start.exists() and bool(self.live()) and self.live()[0]["attached"])
        first=start.read_text()
        self.kill_gui(proc)
        self.eventually(lambda:bool(self.live()) and not self.live()[0]["attached"])
        os.kill(int(first.split()[0]),0)
        again=self.gui_attach("claude","one")
        self.eventually(lambda:bool(self.live()) and self.live()[0]["attached"])
        self.assertEqual(start.read_text(),first)
        self.kill_gui(again)
        self.eventually(lambda:bool(self.live()) and not self.live()[0]["attached"])
    def test_unsafe_workspace_and_directory_rejected(self):
        self.assertNotEqual(self.run_script("attach","codex","../escape").returncode,0)
        (self.root/"workspaces/link").symlink_to(self.root)
        self.assertNotEqual(self.run_script("attach","codex","link").returncode,0)
        base = self.root/"workspaces"
        base.chmod(0o777)
        try:
            result = self.run_script("start","codex","one")
            self.assertNotEqual(result.returncode,0)
            self.assertIn("mode 0700",result.stderr)
            self.assertFalse(self.sock.exists())
        finally:
            base.chmod(0o700)
        self.sock.parent.mkdir(mode=0o755)
        self.assertNotEqual(self.run_script("attach","codex","one").returncode,0)
        self.assertFalse(self.sock.exists())

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--native",type=pathlib.Path,help="Built native candidate, never installed app")
    args,remaining=parser.parse_known_args()
    if args.native:
        NATIVE=args.native.resolve(strict=True)
        if str(NATIVE).startswith("/Applications/") or str(NATIVE).startswith(str(pathlib.Path.home()/"Applications")+"/"):
            parser.error("Use isolated candidate binary")
    unittest.main(argv=[sys.argv[0],*remaining])
