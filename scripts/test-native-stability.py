#!/usr/bin/env python3
"""Bounded real-macOS multi-pane stress and unclean-exit recovery fixture.

Only launches a specified candidate bundle against temporary HOME/config and
synthetic shell fixtures. No actual projects, agent clients, SSH or credentials.
The live installed application and its session files are never touched.

Example: python3 scripts/test-native-stability.py --cell-app dist/Cell.app \
  --duration 180 --recovery-seconds 25 --output /tmp/cell-native-stability.json
"""
import argparse
import fcntl
import json
import os
import pathlib
import re
import select
import signal
import statistics
import struct
import subprocess
import sys
import tempfile
import termios
import time
import tty

HERE = pathlib.Path(__file__).resolve()
DSR = re.compile(rb"\x1b\[(\d+);(\d+)R")
# Protocol known-safe: no OSC clipboard or links, no real file contents.
LINE = (" Cell synthetic output 0123456789 ABCDEF xyz 雪 界 🧪 " * 2).encode() + b"\r\n"
PLAIN = LINE * 1024
ANSI = (b"\x1b[32mPASS\x1b[0m " + LINE) * 384
PANE_COUNT = 8


def atomic(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False) + "\n")
    temporary.replace(path)


def write_all(data):
    v = memoryview(data)
    while v:
        v = v[os.write(1, v):]


def query(row=2, col=3):
    before = time.monotonic_ns()
    write_all(f"\x1b[{row};{col}H\x1b[6n".encode())
    buf = bytearray()
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if not select.select([0], [], [], max(0, deadline - time.monotonic()))[0]:
            break
        data = os.read(0, 4096)
        if not data:
            break
        buf += data
        if any((int(m[1]), int(m[2])) == (row, col) for m in DSR.finditer(buf)):
            return (time.monotonic_ns() - before) / 1e6
        if len(buf) > 65536:
            del buf[:-1024]
    raise RuntimeError("Expected cursor-position reply missing")


def producer(root, args):
    run = (root / "current").read_text().strip()
    directory = root / run
    cwd = pathlib.Path.cwd()
    output = directory / cwd.name
    output.mkdir(exist_ok=True)
    old = termios.tcgetattr(0)
    tty.setraw(0)
    total = 0
    latencies = []
    try:
        rows, cols, *_ = struct.unpack("HHHH", fcntl.ioctl(1, termios.TIOCGWINSZ, b"\x00"*8))
        assert rows >= 2 and cols >= 3, (rows, cols)
        first = query()
        atomic(output / "ready.json", {"pid": os.getpid(), "cwd": str(cwd),
                                       "argv": args, "grid": [rows, cols], "first_dsr_ms": first})
        deadline = time.monotonic() + 30
        while not (directory / "go").exists():
            if time.monotonic() >= deadline:
                raise RuntimeError("Controller did not start fixture")
            time.sleep(.05)
        interval = .75
        next_burst = time.monotonic()
        i = 0
        while True:
            i += 1
            write_all(PLAIN)
            write_all(ANSI)
            total += len(PLAIN) + len(ANSI)
            # Exercise the alternate screen and cursor report after regular heavy updates.
            if i % 7 == 0:
                write_all(b"\x1b[?1049h\x1b[2J")
                latencies.append(query())
                write_all(b"\x1b[?1049l")
            latencies.append(query())
            atomic(output / "progress.json", {"bursts": i, "bytes": total,
                                               "dsr_ms": latencies, "updated": time.time()})
            next_burst += interval
            time.sleep(max(0.0, next_burst - time.monotonic()))
    except (BrokenPipeError, OSError):
        # Closing the controlled PTY should terminate an inert test shell.
        return 0
    except Exception as exc:
        atomic(output / "error.json", {"error": str(exc)})
        return 1
    finally:
        try:
            termios.tcsetattr(0, termios.TCSANOW, old)
        except OSError:
            pass


def leaf(pane, cwd, title=None):
    return {"kind": 0, "first": 0, "second": 0, "ratio": 0, "pane": pane,
            "cwd": str(cwd), **({"title": title} if title else {})}


def seed_layout(paths):
    # Four two-pane tabs across two windows, both focused and inactive PTYs.
    windows = []
    for i in range(2):
        tabs = []
        for j in range(2):
            n = 4*i + 2*j
            first, second = (100 + n*7, 103 + n*7)
            tabs.append({"root": 0, "focus": first if j else second,
                         "title": f"Fixture tab {i*2+j+1}",
                         "nodes": [{"kind": 1 + (j % 2), "first": 1, "second": 2,
                                    "ratio": .45 if j else .55, "pane": 0, "cwd": ""},
                                   leaf(first, paths[n], f"Fixture pane {n+1}"),
                                   leaf(second, paths[n+1])]})
        windows.append({"width": 940, "height": 640, "active": i, "tabs": tabs})
    return {"version": 1, "windows": windows}


def signature(snapshot):
    def build(tab, index):
        node = tab["nodes"][index]
        if node["kind"] == 0:
            return (0, str(pathlib.Path(node["cwd"]).resolve()), node.get("title"))
        return (node["kind"], round(node["ratio"], 3),
                build(tab, node["first"]), build(tab, node["second"]))
    return [(w["active"], [(build(t, t["root"]),
                            str(pathlib.Path(next(n["cwd"] for n in t["nodes"]
                                 if n["kind"] == 0 and n["pane"] == t["focus"])).resolve()),
                            t.get("title")) for t in w["tabs"]]) for w in snapshot["windows"]]


def owned_pid(pid, marker):
    # Check this exact fixture path, not a generic Python or application name.
    result = subprocess.run(["/bin/ps", "-p", str(pid), "-o", "command="],
                            capture_output=True, text=True, timeout=3)
    return result.returncode == 0 and str(marker) in result.stdout


def rss(pid):
    answer = subprocess.check_output(["/bin/ps", "-p", str(pid), "-o", "rss="],
                                     text=True, timeout=4).strip()
    return int(answer) / 1024


def percentile(vals, p):
    ordered = sorted(vals)
    return ordered[min(len(ordered)-1, max(0, int((len(ordered)-1)*p)))]


def controller(args):
    binary = (args.cell_app / "Contents/MacOS/Cell").resolve(strict=True)
    home_path = pathlib.Path.home()
    assert not str(binary).startswith("/Applications/") and not str(binary).startswith(str(home_path/"Applications") + "/"), "Use a separate candidate, not the installed app"
    assert os.access(binary, os.X_OK)
    report = {"candidate_version": subprocess.check_output(["/usr/libexec/PlistBuddy", "-c", "Print :CFBundleVersion", str(binary.parent.parent/"Info.plist")], text=True).strip(),
              "duration_requested_s": args.duration, "recovery_seconds": args.recovery_seconds,
              "pane_count": PANE_COUNT, "runs": [], "status": "incomplete",
              "limitations": ["Synthetic bounded output, not GUI-frame/input latency or an overnight production soak.",
                              "RSS includes mapped/shared pages; not a proof of zero leak or an all-memory measurement.",
                              "Crash recovery restores layout and titles into fresh login processes, not running shell commands."]}
    with tempfile.TemporaryDirectory(prefix="cell-native-stability-") as d:
        root = pathlib.Path(d)
        home = root / "home"
        home.mkdir()
        xdg = root / "xdg"
        conf = xdg / "cell"
        conf.mkdir(parents=True)
        config = conf / "config.toml"
        config.write_text('shell_integration = false\nconfirm_close = false\nfont_family = "Menlo"\nfont_size = 13.0\nscrollback_lines = 25000\nbackground_opacity = 1.0\nglass = false\n')
        snapshot = conf / "config.toml.session.json"
        paths = [root / f"workspace-{i+1}" for i in range(PANE_COUNT)]
        for path in paths:
            path.mkdir()
        seed = seed_layout(paths)
        signature_expected = signature(seed)
        atomic(snapshot, seed)
        snapshot.chmod(0o600)
        shell = root / "inert-fixture.sh"
        import shlex
        shell.write_text("#!/bin/sh\nexec /usr/bin/python3 " + shlex.quote(str(HERE)) +
                         " --producer " + shlex.quote(str(root)) + " -- \"$@\"\n")
        shell.chmod(0o700)
        env = {k: v for k, v in os.environ.items() if k in {"USER", "LOGNAME", "LANG", "LC_ALL", "__CF_USER_TEXT_ENCODING"}}
        env.update(HOME=str(home), XDG_CONFIG_HOME=str(xdg), XDG_DATA_HOME=str(root/"data"),
                   XDG_STATE_HOME=str(root/"state"), ZDOTDIR=str(home), SHELL=str(shell),
                   PATH="/usr/bin:/bin:/usr/sbin:/sbin", TMPDIR=str(root))
        pids = []
        def collect_ready(directory):
            files = [directory / p.name / "ready.json" for p in paths]
            return [json.loads(f.read_text()) for f in files if f.exists()]
        def check_layout():
            data = json.loads(snapshot.read_text())
            return signature(data) == signature_expected and snapshot.stat().st_mode & 0o077 == 0
        try:
            for name, seconds in [("initial", args.duration), ("recovered", args.recovery_seconds)]:
                (root / "current").write_text(name)
                directory = root / name
                directory.mkdir()
                log = root / f"{name}.log"
                run = {"name": name, "requested_s": seconds, "rss_mib": [], "panes": []}
                report["runs"].append(run)
                atomic(args.output, report)
                with log.open("wb") as f:
                    proc = subprocess.Popen([str(binary)], env=env, stdout=f, stderr=f,
                                            start_new_session=True)
                    try:
                        deadline = time.monotonic() + 40
                        ready = []
                        while time.monotonic() < deadline:
                            if proc.poll() is not None:
                                raise RuntimeError("Candidate exited before fixtures ready")
                            ready = collect_ready(directory)
                            if len(ready) == PANE_COUNT:
                                break
                            time.sleep(.15)
                        assert len(ready) == PANE_COUNT, (name, "ready", len(ready))
                        assert sorted(str(pathlib.Path(x["cwd"]).resolve()) for x in ready) == sorted(str(p.resolve()) for p in paths)
                        assert all(x["argv"] == ["-i"] for x in ready), "Unexpected login args"
                        assert len({x["pid"] for x in ready}) == PANE_COUNT
                        if pids:
                            assert not set(pids) & {x["pid"] for x in ready}, "Old process reused"
                        pids.extend(x["pid"] for x in ready)
                        # Wait for the real native periodic session capture to replace the seed.
                        time.sleep(2.6)
                        assert check_layout(), "Saved layout, focus, title or private mode mismatch"
                        (directory / "go").touch()
                        start = time.monotonic()
                        while time.monotonic() - start < seconds:
                            assert proc.poll() is None, f"Unexpected candidate termination: {proc.returncode}"
                            value = rss(proc.pid)
                            if value > args.max_rss_mib:
                                raise RuntimeError(f"RSS guard exceeded: {value:.1f} MiB")
                            run["rss_mib"].append([round(time.monotonic()-start, 2), round(value, 2)])
                            if len(run["rss_mib"]) % 15 == 0:
                                atomic(args.output, report)
                            errors = sorted(directory.glob("*/error.json"))
                            assert not errors, "Fixture terminal reply error: " + "; ".join(f.read_text() for f in errors)
                            time.sleep(1)
                        run["elapsed_s"] = time.monotonic() - start
                        assert check_layout(), "Layout changed during concurrent output"
                        now = time.time()
                        for fixture in ready:
                            progress = json.loads((directory / pathlib.Path(fixture["cwd"]).name / "progress.json").read_text())
                            assert progress["bursts"] >= max(1, int(seconds / 5)), (name, progress["bursts"])
                            assert now - progress["updated"] < 12, "PTY stopped responding"
                            vals = progress["dsr_ms"]
                            run["panes"].append({"pane": pathlib.Path(fixture["cwd"]).name,
                                                 "grid": fixture["grid"], "bursts": progress["bursts"],
                                                 "bytes": progress["bytes"], "queries": len(vals),
                                                 "dsr_p50_ms": statistics.median(vals),
                                                 "dsr_p95_ms": percentile(vals, .95),
                                                 "dsr_max_ms": max(vals)})
                        run["total_bytes"] = sum(x["bytes"] for x in run["panes"])
                        run["queries"] = sum(x["queries"] for x in run["panes"])
                        run["rss_first_mib"] = run["rss_mib"][0][1]
                        run["rss_peak_mib"] = max(x[1] for x in run["rss_mib"])
                        values = [x[1] for x in run["rss_mib"]]
                        tail = max(1, len(values)//4)
                        prior = max(1, len(values)//2)
                        run["rss_tail_median_mib"] = statistics.median(values[-tail:])
                        run["rss_middle_median_mib"] = statistics.median(values[prior-tail:prior])
                        print(f"{name}: {PANE_COUNT} live panes, {run['total_bytes']/1048576:.1f} MiB, {run['queries']} verified replies, RSS first/peak/tail {run['rss_first_mib']:.1f}/{run['rss_peak_mib']:.1f}/{run['rss_tail_median_mib']:.1f} MiB", flush=True)
                        # Deliberate abrupt exit of this *one* independently spawned candidate.
                        if name == "initial":
                            proc.kill()
                            proc.wait(timeout=8)
                            assert proc.returncode == -signal.SIGKILL
                            run["abrupt_exit"] = True
                        else:
                            proc.terminate()
                            proc.wait(timeout=8)
                        assert check_layout(), "Corrupted or missing snapshot after exit"
                    finally:
                        if proc.poll() is None:
                            proc.kill()
                            proc.wait(timeout=8)
                        # After unclean exit all old PTYs should be hung up, not left alive.
                        observed = collect_ready(directory)
                        deadline = time.monotonic() + 8
                        while time.monotonic() < deadline and any(owned_pid(x["pid"], root) and owned_pid(x["pid"], HERE) for x in observed):
                            time.sleep(.2)
                        remaining = [x["pid"] for x in observed if owned_pid(x["pid"], root) and owned_pid(x["pid"], HERE)]
                        run["orphan_fixture_pids"] = len(remaining)
                        for pid in remaining:
                            # Only our synthetic producer (verify below by unique scratch cwd).
                            if owned_pid(pid, root) and owned_pid(pid, HERE):
                                os.kill(pid, signal.SIGKILL)
                        assert not remaining, "Orphaned controlled PTY producers after app exit"
                        atomic(args.output, report)
            report["status"] = "pass"
            report["crash_recovery"] = "fresh distinct login PTYs; same window/tab/split layout, cwd, title, focus; private snapshot"
        except Exception as exc:
            report["status"] = "fail"
            report["error"] = str(exc)
            raise
        finally:
            atomic(args.output, report)
    print("PASS bounded native multi-pane stress and abrupt process recovery", flush=True)
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--producer", type=pathlib.Path, help=argparse.SUPPRESS)
    p.add_argument("--cell-app", type=pathlib.Path)
    p.add_argument("--duration", type=int, default=180)
    p.add_argument("--recovery-seconds", type=int, default=25)
    p.add_argument("--max-rss-mib", type=int, default=1536)
    p.add_argument("--output", type=pathlib.Path)
    a, rest = p.parse_known_args()
    if a.producer:
        return producer(a.producer, rest[1:] if rest[:1] == ["--"] else rest)
    if rest or not a.cell_app or not a.output or not 10 <= a.duration <= 1800 or not 5 <= a.recovery_seconds <= 120:
        p.error("Give an independent --cell-app, --output, duration 10–1800s, recovery 5–120s")
    return controller(a)


if __name__ == "__main__":
    sys.exit(main())
