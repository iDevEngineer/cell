#!/usr/bin/env python3
"""Real isolated native placement test; uses macOS Accessibility only for the
test app PID and never opens/changes the installed app or the user's sessions."""
import argparse, json, os, pathlib, signal, subprocess, tempfile, time

AX_SOURCE = r"""
import AppKit
import ApplicationServices
import Foundation
func fail(_ message: String) -> Never { fputs(message + "\n", stderr); exit(1) }
guard AXIsProcessTrusted() else { fail("Accessibility permission required for this test process") }
let args = CommandLine.arguments
guard args.count >= 3, let pid = Int32(args[1]) else { fail("PID and action required") }
let app = AXUIElementCreateApplication(pid)
var raw: CFTypeRef?
guard AXUIElementCopyAttributeValue(app, kAXWindowsAttribute as CFString, &raw) == .success,
      let windows = raw as? [AXUIElement] else { fail("Cannot read test windows") }
func frame(_ win: AXUIElement) -> [Double] {
    var p: CFTypeRef?, s: CFTypeRef?
    var point = CGPoint.zero, size = CGSize.zero
    guard AXUIElementCopyAttributeValue(win, kAXPositionAttribute as CFString, &p) == .success,
          AXUIElementCopyAttributeValue(win, kAXSizeAttribute as CFString, &s) == .success,
          let pp = p, let ss = s,
          AXValueGetValue(pp as! AXValue, .cgPoint, &point),
          AXValueGetValue(ss as! AXValue, .cgSize, &size) else { fail("Cannot read test window frame") }
    return [point.x, point.y, size.width, size.height]
}
if args[2] == "list" {
    print(String(data: try! JSONSerialization.data(withJSONObject: windows.map(frame)), encoding:.utf8)!)
    exit(0)
}
guard args.count >= 4, let index = Int(args[3]), windows.indices.contains(index) else { fail("Bad test window index") }
let win = windows[index]
if args[2] == "close" {
    var button: CFTypeRef?
    guard AXUIElementCopyAttributeValue(win,kAXCloseButtonAttribute as CFString,&button) == .success,
          let button = button,
          AXUIElementPerformAction(button as! AXUIElement,kAXPressAction as CFString) == .success else { fail("Cannot close test window") }
    exit(0)
}
guard args[2] == "set", args.count == 8,
      let x = Double(args[4]), let y = Double(args[5]), let w = Double(args[6]), let h = Double(args[7])
else { fail("Bad window frame") }
var position = CGPoint(x:x,y:y), size = CGSize(width:w,height:h)
guard AXUIElementSetAttributeValue(win,kAXSizeAttribute as CFString,AXValueCreate(.cgSize,&size)!) == .success,
      AXUIElementSetAttributeValue(win,kAXPositionAttribute as CFString,AXValueCreate(.cgPoint,&position)!) == .success
else { fail("Cannot move/resize test window") }
"""

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--binary",required=True,type=pathlib.Path)
args=p.parse_args()
binary=args.binary.resolve(strict=True)
if str(binary).startswith("/Applications/") or str(binary).startswith(str(pathlib.Path.home()/"Applications")+"/"):
    p.error("Use an independent test candidate binary")
with tempfile.TemporaryDirectory(prefix="cell-position-test-") as tmp:
    root=pathlib.Path(tmp)
    helper=root/"ax"; source=root/"ax.swift"
    source.write_text(AX_SOURCE)
    subprocess.run(["/usr/bin/swiftc","-module-cache-path",str(root/"swift-cache"),str(source),"-o",str(helper)],check=True, timeout=90)
    home=root/"home"; home.mkdir()
    configdir=root/"xdg/cell"; configdir.mkdir(parents=True)
    (configdir/"config.toml").write_text("shell_integration = false\nconfirm_close = false\n")
    state=configdir/"config.toml.session.json"
    log=root/"shell-log"
    shell=root/"inert"
    shell.write_text(f'#!/usr/bin/python3\nimport os, sys, time, json\nwith open({str(log)!r},"a") as f: f.write(json.dumps({{"cwd":os.getcwd(),"args":sys.argv[1:]}})+"\\n")\nwhile True: time.sleep(1)\n')
    shell.chmod(0o700)
    env=dict(os.environ,HOME=str(home),XDG_CONFIG_HOME=str(root/"xdg"),SHELL=str(shell),ZDOTDIR=str(home))
    env.pop("CELL_NO_RESTORE",None)
    tab=lambda n:{"root":0,"focus":n,"nodes":[{"kind":0,"first":0,"second":0,"ratio":0,"pane":n,"cwd":str(home)}]}
    # Old v1 snapshot with no positions.
    state.write_text(json.dumps({"version":1,"windows":[{"width":720,"height":480,"active":0,"tabs":[tab(1)]},{"width":800,"height":520,"active":0,"tabs":[tab(2)]}]}))
    state.chmod(0o600)
    def start():
        return subprocess.Popen([str(binary)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    def stop(proc):
        if proc.poll() is None:
            os.killpg(proc.pid,signal.SIGTERM)
            try:proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL);proc.wait()
    def ax(proc,*args):
        return subprocess.check_output([str(helper),str(proc.pid),*map(str,args)],text=True,stderr=subprocess.PIPE,timeout=4)
    def frames(proc):
        return json.loads(ax(proc,"list"))
    def same(actual,expected):
        return len(actual)==len(expected) and all(abs(a-b)<=3 for x,y in zip(sorted(actual),sorted(expected)) for a,b in zip(x,y))
    def wait(check,label):
        deadline=time.monotonic()+15
        last=None
        while time.monotonic()<deadline:
            try:
                last=check()
                if last: return
            except (OSError,ValueError,subprocess.SubprocessError) as e: last=str(e)
            time.sleep(.15)
        raise AssertionError(f"{label}: {last}")
    desired=[[130,120,730,510],[260,250,850,570]]
    proc=start()
    try:
        wait(lambda:len(frames(proc))==2,"Two windows restored")
        ax(proc,"set",0,*desired[0])
        # AX order can change after move: select the window that has not yet
        # reached the first exact rectangle, without touching any other app.
        first=frames(proc)
        other=next(i for i,f in enumerate(first) if not same([f],[desired[0]]))
        ax(proc,"set",other,*desired[1])
        wait(lambda:same(frames(proc),desired),"Real native move and resize")
        # Wait for the durable snapshot to contain both matching dimensions and origins.
        wait(lambda:all(w.get("origin") for w in json.loads(state.read_text())["windows"]) and
             sorted((w["width"],w["height"]) for w in json.loads(state.read_text())["windows"])==[(730,510),(850,570)],"Saved moved/resized geometry")
        print("Native move/resize: both windows persisted",flush=True)
    finally: stop(proc)
    proc=start()
    try:
        wait(lambda:same(frames(proc),desired),"Reopen exact geometry")
        print("Restart: both native windows restored position and size",flush=True)
        # Intentionally close one then close the remaining window. This should
        # clear the layout but remember only the last closed geometry.
        current=frames(proc)
        close_first=next(i for i,f in enumerate(current) if same([f],[desired[0]]))
        ax(proc,"close",close_first)
        wait(lambda:same(frames(proc),[desired[1]]),"First window closed")
        ax(proc,"close",0)
        wait(lambda:json.loads(state.read_text())["windows"]==[] and
             json.loads(state.read_text()).get("last_geometry",{}).get("width")==850,
             "Last closed geometry saved; closed tabs not retained")
        print("Last window close: retained geometry only, empty layout",flush=True)
    finally: stop(proc)
    proc=start()
    try:
        wait(lambda:same(frames(proc),[desired[1]]),"Fresh window uses last closed geometry")
        print("Reopen after close-all: one fresh shell, same native frame",flush=True)
    finally: stop(proc)
    # Removed-monitor pathological origin + oversize window; safely fit current screen.
    data=json.loads(state.read_text())
    data["windows"]=[];data["last_geometry"]={"width":4096,"height":2560,"origin":{"x":90000,"y":-90000}}
    state.write_text(json.dumps(data));state.chmod(0o600)
    proc=start()
    try:
        wait(lambda:len(frames(proc))==1 and abs(frames(proc)[0][0])<10000 and abs(frames(proc)[0][1])<10000 and frames(proc)[0][3]<2560,
             "Offscreen placement clamped")
        print("Offscreen/oversized fallback: safely reachable",flush=True)
    finally: stop(proc)
    assert all(json.loads(line)["args"]==["-i"] for line in log.read_text().splitlines())
    print("PASS native position + size, clean close/reopen, old snapshot and offscreen fallback; no command replay")
