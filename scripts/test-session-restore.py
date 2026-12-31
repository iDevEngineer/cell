#!/usr/bin/env python3
"""Opt-in native restart smoke test. Never runs the installed app itself.

Usage: /usr/bin/python3 scripts/test-session-restore.py --binary dist/cell-native
       /usr/bin/python3 scripts/test-session-restore.py --cell-app dist/Cell.app
Opens and closes only disposable native windows and inert PTYs in an isolated
temporary home and config. Does not run the user's shells, profile or commands.
"""
import argparse, os, pathlib, json, subprocess, time, signal, tempfile, atexit
parser = argparse.ArgumentParser(description=__doc__)
source = parser.add_mutually_exclusive_group(required=True)
source.add_argument("--binary", help="Separate build executable (e.g. dist/cell-native)")
source.add_argument("--cell-app", help="Separate candidate bundle (e.g. dist/Cell.app)")
args = parser.parse_args()
binary = pathlib.Path(args.binary if args.binary else pathlib.Path(args.cell_app) / "Contents" / "MacOS" / "Cell").resolve()
if not binary.is_file() or not os.access(binary, os.X_OK):
    raise SystemExit("Expected a built executable")
if str(binary).startswith("/Applications/") or str(binary).startswith(str(pathlib.Path.home()/"Applications")+"/"):
    raise SystemExit("Use a separate project build or candidate bundle, not the installed app")
tmp = tempfile.TemporaryDirectory(prefix="cell-restart-smoke-")
atexit.register(tmp.cleanup)
root = pathlib.Path(tmp.name)
home = root / 'fake-home'; home.mkdir(exist_ok=True)
xdg = root / 'isolated-config'; conf = xdg / 'cell'; conf.mkdir(parents=True, exist_ok=True)
config = conf / 'config.toml'
config.write_text('font_size = 14.0\nshell_integration = false\nconfirm_close = false\n')
log = root / 'isolated-shell.jsonl'
if log.exists(): log.unlink()
paths = [root / 'workspace one', root / 'workspace two', root / 'workspace-three', root/'workspace-four', root/'workspace-five']
for d in paths: d.mkdir(exist_ok=True)
shell = root / 'isolated-shell'
# A fresh inert process for each pane, logs cwd/argv with absolute paths and no interactive dotfiles.
shell.write_text('#!/usr/bin/python3\nimport sys, os, json, time\np='+repr(str(log))+'\nwith open(p,"a") as f: f.write(json.dumps({"cwd":os.getcwd(),"argv":sys.argv[1:]})+"\\n")\nwhile True: time.sleep(1)\n')
shell.chmod(0o700)
def leaf(n, cwd, title=None):
    return {"kind":0,"first":0,"second":0,"ratio":0.0,"pane":n,"cwd":str(cwd), **({"title":title} if title else {})}
def split(kind, first, second, ratio):
    return {"kind":kind,"first":first,"second":second,"ratio":ratio,"pane":0,"cwd":""}
seed = {"version":1,"windows":[
    {"width":900,"height":650,"active":1,"tabs":[
        {"root":4,"focus":110,"title":"Build 雪","nodes":[leaf(19,paths[0],"Terminal 雪"),leaf(110,paths[1]),leaf(20,paths[2]),split(2,1,2,.45),split(1,0,3,.35)]},
        {"root":0,"focus":88,"nodes":[leaf(88,paths[3])]}]},
    {"width":800,"height":600,"active":0,"tabs":[{"root":0,"focus":999,"nodes":[leaf(999,paths[4])]}]}]}
snapshot = conf / 'config.toml.session.json'
snapshot.write_text(json.dumps(seed)); snapshot.chmod(0o600)
expected = sorted(str(p.resolve()) for p in paths)
env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(xdg), SHELL=str(shell), ZDOTDIR=str(home))
env.pop('CELL_NO_RESTORE',None)
def signature(data):
    def build(tab,index):
        node=tab["nodes"][index]
        if node["kind"]==0: return (0, str(pathlib.Path(node["cwd"]).resolve()), node.get("title"))
        return (node["kind"],round(node["ratio"],3),build(tab,node["first"]),build(tab,node["second"]))
    return [(w["active"], [(build(t,t["root"]), next(n["cwd"] for n in t["nodes"] if n["kind"]==0 and n["pane"] == t["focus"]), t.get("title")) for t in w["tabs"]]) for w in data["windows"]]
want = signature(seed)
for number in (1,2):
    out=root/f'gui-{number}.log'
    with open(out,'wb') as f:
        # Session group is ours only; kill only this specific executable and descendants.
        proc=subprocess.Popen([str(binary)], env=env, stdout=f, stderr=f, start_new_session=True)
        try:
            expected_count = number*len(paths)
            deadline = time.monotonic()+20
            while time.monotonic()<deadline:
                if proc.poll() is not None: raise RuntimeError(f'App exited {proc.returncode}: {out.read_text(errors="replace")[-3000:]}')
                lines = log.read_text().splitlines() if log.exists() else []
                if len(lines)>=expected_count: break
                time.sleep(.15)
            assert len(lines)==expected_count, (number,lines,out.read_text(errors="replace")[-3000:])
            chunk=[json.loads(l) for l in lines[-len(paths):]]
            assert sorted(x['cwd'] for x in chunk)==expected, chunk
            assert all(x['argv']==['-i'] for x in chunk), chunk
            time.sleep(2.6)
            actual=json.loads(snapshot.read_text())
            assert signature(actual)==want, (signature(actual),want)
            assert all('command' not in json.dumps(w) for w in actual['windows'])
            assert len(actual['windows'])==2
            assert snapshot.stat().st_mode & 0o077==0
            print(f'Launch {number}: fresh login PTYs={len(chunk)}, 2 windows, 3 tabs, 2 splits, cwd/focus/ratio/title restored, argv only -i, private atomic snapshot preserved',flush=True)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try: proc.wait(timeout=4)
                except subprocess.TimeoutExpired: os.killpg(proc.pid,signal.SIGKILL); proc.wait()
            time.sleep(0.5)
print("PASS two isolated real native launches/restart")
