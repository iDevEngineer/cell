#!/usr/bin/env python3
"""Same-machine GUI PTY benchmark, not a frame-present or human-input latency test.

Run from the Cell repo on macOS. Launches *new* one-shot app instances with
temporary configs; never uses the user's interactive shell, terminal history,
or normal Ghostty/Cell settings. Ghostty needs activation to open its initial
window, so windows briefly appear and close automatically. A scratch path in
each launch's command line is the only cleanup selector.
"""
import argparse
import fcntl
import hashlib
import json
import os
import plistlib
from pathlib import Path
import re
import select
import shlex
import signal
import statistics
import struct
import subprocess
import sys
import tempfile
import termios
import time
import tty

HERE = Path(__file__).resolve()
ROOT = HERE.parents[1]
DSR = re.compile(rb"\x1b\[(\d+);(\d+)R")
PAIR = {"Ghostty": "/Applications/Ghostty.app",
        "Cell": "/Applications/Cell.app"}
EXEC = {"Ghostty": "ghostty", "Cell": "Cell"}

def atomic_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)

def all_write(data):
    while data:
        n = os.write(1, data)
        data = data[n:]

def cursor_roundtrip(row=3, col=5, timeout=5):
    start = time.perf_counter_ns()
    all_write(("\x1b[%d;%dH\x1b[6n" % (row, col)).encode("ascii"))
    result = bytearray()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not select.select([0], [], [], max(0, deadline-time.monotonic()))[0]:
            break
        chunk = os.read(0, 4096)
        if not chunk:
            break
        result += chunk
        for match in DSR.finditer(result):
            if (int(match[1]), int(match[2])) == (row, col):
                return (time.perf_counter_ns()-start)/1e6
        if len(result) > 65536:
            result[:] = result[-1024:]
    raise RuntimeError("No expected terminal cursor report after output; received %r" % bytes(result[:100]))

def emit(data, repeats=1):
    start = time.perf_counter_ns()
    for _ in range(repeats):
        for off in range(0, len(data), 32768):
            all_write(data[off:off+32768])
    # Matched query is an ordered VT parser barrier, not proof pixels were presented.
    cursor_roundtrip()
    elapsed = (time.perf_counter_ns()-start)/1e6
    written = len(data)*repeats
    return {"elapsed_ms": elapsed, "bytes": written, "mib_s": written/1048576/(elapsed/1000)}

def producer(directory):
    d = Path(directory)
    ready = time.time_ns()  # wall clock common across processes on macOS CPython
    size = struct.unpack("HHHH", fcntl.ioctl(1, termios.TIOCGWINSZ, b"\0"*8))
    old = termios.tcgetattr(0)
    tty.setraw(0)
    try:
        first_query = cursor_roundtrip()
        atomic_json(d/"ready.json", {"pid": os.getpid(), "ppid": os.getppid(),
                                     "size": list(size), "ready_ns": ready,
                                     "first_query_ms": first_query,
                                     "first_query_ready_ns": time.time_ns()})
        deadline = time.monotonic()+12
        while not (d/"go").exists():
            if time.monotonic() >= deadline:
                raise RuntimeError("Controller did not release idle sample")
            time.sleep(.02)
        # same 72-character ASCII lines in both terminal emulators.
        line = (b"ABCDEFGHIJ 0123456789 abcdefghij " * 3)[:72] + b"\r\n"
        # Longer, synthetic-only stream for an optional external sample(1)
        # profile. Never mix these instrumented runs into timing results.
        if (d/"profile").exists():
            stop = time.monotonic() + 3.0
            while time.monotonic() < stop:
                emit(line * 16000)
        plain = emit(line * 16000)
        color = b"\x1b[32mPASS\x1b[0m  " + line
        ansi = emit(color * 8000)
        # 20 representative text updates / frame-sized bursts with cursor query.
        # Not a keyboard event (PTY-level round trip) and not display frame time.
        latencies = []
        for i in range(20):
            t = time.perf_counter_ns()
            all_write(b"\x1b[H\x1b[2J" + (line * 20))
            cursor_roundtrip(3, 5)
            latencies.append((time.perf_counter_ns()-t)/1e6)
        result = {"plain": plain, "ansi": ansi, "tui_roundtrip_ms": latencies}
        if (d/"sustained").exists():
            repeats = int((d/"sustained").read_text())
            result["sustained_plain"] = emit(line * 16000, repeats)
            result["sustained_ansi"] = emit(color * 8000, repeats)
        atomic_json(d/"result.json", result)
        all_write(b"\x1b[0m\x1b[2J\x1b[HBenchmark complete.\r\n")
        time.sleep(.35)
        return 0
    except Exception as e:
        atomic_json(d/"result.json", {"error": str(e)})
        return 1
    finally:
        termios.tcsetattr(0, termios.TCSANOW, old)

def process_lines():
    return subprocess.check_output(["/bin/ps", "-axo", "pid=,ppid=,rss=,time=,command="], text=True).splitlines()

def find_instance(app, d):
    exe = str(Path(PAIR[app])/"Contents/MacOS"/EXEC[app])
    marker = str(d)
    results = []
    for ln in process_lines():
        parts = ln.strip().split(None, 4)
        if len(parts) != 5:
            continue
        if (parts[4] == exe or parts[4].startswith(exe + " ")) and marker in parts[4]:
            results.append((int(parts[0]), int(parts[2]), parts[3]))
    if len(results) != 1:
        return None
    return results[0]

def cpu_seconds(s):
    # BSD ps elapsed CPU time [days-]hh:mm:ss.xx or mm:ss.xx
    if "-" in s:
        days, s = s.split("-", 1)
        base = int(days)*86400
    else:
        base = 0
    clock = 0
    for part in s.split(":"):
        clock = clock*60 + float(part)
    return base + clock

def poll_json(p, deadline):
    while time.monotonic() < deadline:
        if p.is_file():
            return json.loads(p.read_text())
        time.sleep(.02)
    raise RuntimeError(f"Timeout waiting for {p.name}")

def args_for(app, d):
    command = shlex.join(["/usr/bin/python3", str(HERE), "--producer", str(d)])
    # Ghostty's -g background launch suppresses its initial terminal on this Mac.
    # Use the same active, newly launched instance workflow for both.
    prefix = ["/usr/bin/open", "-na", PAIR[app], "--args"]
    if app == "Ghostty":
        return prefix + [
            "--config-default-files=false", "--window-save-state=never", "--initial-window=true",
            "--font-family=Menlo", "--font-size=13", "--window-width=100", "--window-height=30",
            "--window-padding-x=0", "--window-padding-y=0", "--shell-integration=none",
            "--scrollback-limit-lines=10000", "--quit-after-last-window-closed=true",
            "--confirm-close-surface=false", "--command="+command
        ]
    config = d/"cell.toml"
    config.write_text('font_family = "Menlo"\nfont_size = 13.0\nscrollback_lines = 10000\n'
                      'shell_integration = false\nconfirm_close = false\n'
                      'padding_x = 0.0\npadding_y = 0.0\nbackground_opacity = 1.0\nglass = false\n')
    return prefix + ["--config", str(config), "--cols", "100", "--rows", "30", "--cmd", command]

def run_sample(app, d, idx, startup_timeout=45, profile=False, sustained=0):
    d.mkdir()
    argv = args_for(app, d)
    sample = {"app": app, "round": idx}
    t0 = time.time_ns()
    deadline = time.monotonic()+startup_timeout
    try:
        subprocess.run(argv, capture_output=True, check=True, timeout=10)
        ready = poll_json(d/"ready.json", deadline)
        sample.update(ready)
        sample["startup_command_ms"] = (ready["ready_ns"]-t0)/1e6
        sample["startup_dsr_ms"] = (ready["first_query_ready_ns"]-t0)/1e6
        if ready["size"][:2] != [30,100]:
            raise RuntimeError("Unexpected PTY grid: %s (expected 30x100)" % ready["size"][:2])
        readings = []
        idle_start = time.perf_counter()
        for i in range(4):
            instance = find_instance(app, d)
            if instance is None:
                raise RuntimeError("Could not uniquely identify benchmark instance")
            readings.append(instance)
            if i != 3:
                time.sleep(.4)
        if len({x[0] for x in readings}) != 1:
            raise RuntimeError("App process changed during idle sample")
        sample["idle_rss_mib"] = statistics.median(x[1]/1024 for x in readings)
        sample["idle_cpu_seconds"] = cpu_seconds(readings[-1][2]) - cpu_seconds(readings[0][2])
        sample["idle_sample_duration_s"] = time.perf_counter()-idle_start
        if sustained:
            (d/"sustained").write_text(str(sustained))
        sampler = None
        if profile:
            (d/"profile").touch()
            # Same fresh synthetic child; record only the candidate's call graph.
            sampler = subprocess.Popen(
                ["/usr/bin/sample", str(readings[0][0]), "2", "1", "-file", str(d/"sample.txt")],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        (d/"go").touch()
        if sampler:
            _, err = sampler.communicate(timeout=10)
            sample["profile_result"] = {"exit": sampler.returncode, "stderr": err}
        sample.update(poll_json(d/"result.json", deadline))
        if "error" in sample:
            raise RuntimeError(sample["error"])
        sample["tui_roundtrip_median_ms"] = statistics.median(sample["tui_roundtrip_ms"])
        sample["tui_roundtrip_p95_ms"] = sorted(sample["tui_roundtrip_ms"])[18]
        print(f'{app} #{idx}: startup+DSR {sample["startup_dsr_ms"]:.1f} ms, RSS {sample["idle_rss_mib"]:.1f} MiB, plain {sample["plain"]["mib_s"]:.2f} MiB/s, ANSI {sample["ansi"]["mib_s"]:.2f} MiB/s, TUI query median {sample["tui_roundtrip_median_ms"]:.2f} ms', flush=True)
    except Exception as e:
        sample["error"] = str(e)
        print(f"{app} #{idx}: INVALID: {e}", flush=True)
    finally:
        # One-shot shell normally exits and window closes. On timeout, only
        # terminate the exact newly created process identified by its scratch
        # marker; never use killall, a bundle ID, or a name-only process match.
        for _ in range(10):
            instance = find_instance(app, d)
            if instance is None:
                break
            time.sleep(.1)
        instance = find_instance(app, d)
        if instance is not None:
            os.kill(instance[0], signal.SIGTERM)
            time.sleep(.35)
        atomic_json(d/"sample.json", sample)
    return sample

def metadata():
    def cmd(args):
        return subprocess.check_output(args, text=True).strip()
    return {
        "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "macos": cmd(["/usr/bin/sw_vers", "-productVersion"]),
        "architecture": cmd(["/usr/bin/uname", "-m"]),
        "hardware_model": cmd(["/usr/sbin/sysctl", "-n", "hw.model"]),
        "ram_bytes": cmd(["/usr/sbin/sysctl", "-n", "hw.memsize"]),
        "ghostty": cmd(["/Applications/Ghostty.app/Contents/MacOS/ghostty", "+version"]).splitlines()[0],
        "cell": cmd([PAIR["Cell"]+"/Contents/MacOS/Cell", "--version"]),
        "executable_sha256": {app: hashlib.sha256((Path(path)/"Contents/MacOS"/EXEC[app]).read_bytes()).hexdigest()
                              for app, path in PAIR.items()},
        "cell_build": cmd(["/usr/libexec/PlistBuddy", "-c", "Print :CFBundleVersion", PAIR["Cell"]+"/Contents/Info.plist"]),
        "font": "Menlo 13 pt",
        "grid_cols_rows": [100,30],
        "scrollback_lines": 10000,
        "mode": "GUI fresh instance; PTY query barrier; not frame-present or keyboard latency"
    }

def summarize(samples):
    summary = {}
    for app in PAIR:
        valid = [s for s in samples if s["app"] == app and "error" not in s]
        if not valid:
            summary[app] = {"valid": 0}
            continue
        metrics = {
            "startup_command_ms": [s["startup_command_ms"] for s in valid],
            "startup_dsr_ms": [s["startup_dsr_ms"] for s in valid],
            "idle_rss_mib": [s["idle_rss_mib"] for s in valid],
            "idle_cpu_seconds_1_2s": [s["idle_cpu_seconds"] for s in valid],
            "plain_mib_s": [s["plain"]["mib_s"] for s in valid],
            "ansi_mib_s": [s["ansi"]["mib_s"] for s in valid],
            "tui_roundtrip_median_ms": [s["tui_roundtrip_median_ms"] for s in valid],
            "tui_roundtrip_p95_ms": [s["tui_roundtrip_p95_ms"] for s in valid],
        }
        if all("sustained_plain" in s and "sustained_ansi" in s for s in valid):
            metrics["sustained_plain_mib_s"] = [s["sustained_plain"]["mib_s"] for s in valid]
            metrics["sustained_ansi_mib_s"] = [s["sustained_ansi"]["mib_s"] for s in valid]
        summary[app] = {"valid": len(valid), **{k: {"median": statistics.median(v),
                             "min": min(v), "max": max(v)} for k,v in metrics.items()}}
    return summary

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--producer", help=argparse.SUPPRESS)
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--baseline-cell-app", type=Path, default=None,
                   help="Optional prior signed Cell .app; rotate comparison order with Ghostty and candidate")
    p.add_argument("--startup-timeout", type=int, default=45,
                   help="Bound each run; timeout samples are retained and excluded from paired summary")
    p.add_argument("--sustained-repeats", type=int, choices=range(0,41), default=0, metavar="0–40",
                   help="Optional extra sustained stream: repeat plain and ANSI batches (0 disables)")
    p.add_argument("--profile", action="store_true",
                   help="Single Cell-only 2 s sample(1) profile while emitting sustained synthetic output")

    p.add_argument("--output", type=Path, default=None)
    p.add_argument("--cell-app", type=Path, default=None,
                   help="Optional signed candidate .app bundle instead of installed Cell")
    args = p.parse_args()
    if args.producer:
        return producer(args.producer)
    if not 1 <= args.rounds <= 10:
        p.error("rounds 1–10")
    if not 5 <= args.startup_timeout <= 120:
        p.error("startup timeout 5–120 seconds")
    if args.profile and args.baseline_cell_app:
        p.error("profile one app at a time with --cell-app")
    if args.cell_app:
        PAIR["Cell"] = str(args.cell_app.resolve())
    if args.baseline_cell_app:
        PAIR["Cell baseline"] = str(args.baseline_cell_app.resolve())
        with (args.baseline_cell_app / "Contents/Info.plist").open("rb") as f:
            EXEC["Cell baseline"] = plistlib.load(f)["CFBundleExecutable"]
    if args.profile:
        PAIR.pop("Ghostty")
    out = args.output.resolve() if args.output else Path(tempfile.mkdtemp(prefix="benchmark-", dir=ROOT/"dist"))
    out.mkdir(parents=True, exist_ok=True)
    if list(out.iterdir()):
        p.error("output directory must be empty")
    result = {"metadata": metadata(), "samples": [], "profile_only": args.profile, "sustained_repeats": args.sustained_repeats}
    print(json.dumps(result["metadata"]), flush=True)
    for i in range(1, (1 if args.profile else args.rounds)+1):
        if args.profile:
            order = ["Cell"]
        elif args.baseline_cell_app:
            # Rotate all positions; odd/even reversal mitigates warm-cache/order bias.
            labels = ["Ghostty", "Cell", "Cell baseline"]
            offset = (i-1)//2 % 3
            order = labels[offset:] + labels[:offset]
            if i % 2 == 0:
                order.reverse()
        else:
            order = ["Ghostty", "Cell"] if i%2 else ["Cell", "Ghostty"]
        for app in order:
            sample = run_sample(app, out/f"{i}-{app.lower().replace(' ', '-')}", i, args.startup_timeout, args.profile, args.sustained_repeats)
            result["samples"].append(sample)
            result["summary"] = summarize(result["samples"])
            # Main paired summary strictly includes rounds with all requested apps valid.
            complete = {j for j in range(1,i+1)
                        if {s["app"] for s in result["samples"] if s["round"] == j and "error" not in s} == set(PAIR)}
            result["complete_rounds"] = sorted(complete)
            result["paired_summary"] = summarize([s for s in result["samples"] if s["round"] in complete])
            atomic_json(out/"results.json", result)
    print(json.dumps(result["summary"], indent=2), flush=True)
    print(f"REPORT={out/'results.json'}", flush=True)
    return 0 if all("error" not in s for s in result["samples"]) else 1

if __name__ == "__main__":
    raise SystemExit(main())
