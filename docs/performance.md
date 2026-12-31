# Cell build 22 — performance baseline (31 December 2026)

**Baseline:** Keep the proven runtime intact unless a measured improvement is verified. Cell
starts faster and uses less idle memory in this comparison, but Ghostty retains
a substantial advantage on large output streams. Optimise only after profiling
the measured bottleneck and verifying protocol/rendering correctness.

## Reproducible baseline

Apple Silicon Mac16,13; 24 GiB RAM; macOS 26.6.2; signed release Cell 0.1.0
build 22 vs Ghostty 1.4.0. Six complete alternating paired rounds, **12 valid
samples, zero failures**, at Menlo 13 pt, 100 × 30 PTY cells, 10,000 scrollback
lines, scratch configuration and disposable producer processes. Same active
window launch workflow for both.

```sh
/usr/bin/python3 scripts/benchmark-terminal.py --rounds 6 \
  --startup-timeout 15 --sustained-repeats 25 \
  --cell-app "$PWD/dist/Cell.app" --output /tmp/cell-benchmark-build22
```

Each short sample writes 1,184,000 plain bytes and 712,000 coloured ANSI bytes;
each subsequent sustained sample writes 29,600,000 plain bytes and 17,800,000
ANSI bytes, after the same short/update workload. Each timed stream ends with
an ordered cursor-report barrier. That barrier demonstrates VT/PTY parsing
completion, **not** actual GPU presentation or physical keyboard-to-screen
latency. Memory is the terminal app process RSS, not combined process-tree
memory or GPU allocations. These results are paired descriptive statistics,
not confidence intervals or claims for every hardware configuration.

## Six paired medians (min–max)

| Metric | Cell build 22 | Ghostty 1.4.0 | Cell vs Ghostty |
|---|---:|---:|---:|
| Launch to first DSR, ms | 264.2 (234.6–275.7) | 326.5 (309.4–344.4) | 19.1% shorter |
| Idle RSS, MiB | 96.82 (93.55–96.97) | 110.44 (110.24–110.65) | 12.3% lower |
| Short plain output, MiB/s | 75.59 (69.61–80.73) | 125.45 (113.92–135.45) | 39.7% lower |
| Short ANSI output, MiB/s | 118.25 (106.48–138.84) | 124.21 (112.53–132.96) | 4.8% lower |
| Sustained plain, MiB/s | 154.46 (129.56–162.98) | 220.81 (205.10–265.30) | 30.0% lower |
| Sustained ANSI, MiB/s | 145.20 (115.13–176.07) | 218.38 (127.76–250.84) | 33.5% lower |
| Synthetic PTY roundtrip median, ms | 0.0471 (0.0411–0.0570) | 0.0644 (0.0615–0.0687) | 26.9% shorter |
| Synthetic PTY roundtrip p95, ms | 0.0742 (0.0555–0.1409) | 0.0962 (0.0870–0.1408) | 22.9% shorter |

The per-sample idle CPU delta over about 1.2 s was 0.015s Cell vs 0.035s
Ghostty, but the BSD process-time resolution is coarse relative to that
short interval. Do not infer battery-life gains from it.

The supplemental 0.4s RSS observer ran only in rounds 4–6 and slightly
perturbed those timings equally within each pair. App RSS after completed
streams was 106.73–106.88MiB across the two captured Cell finish samples, and
119.61–119.81MiB across the three captured Ghostty finish samples. Active
snapshots are sparse because the streams complete in under a second. This
is a sanity check rather than peak-RSS measurement, and is inadequate for
proving absence of leaks or predicting long-running, multi-session memory.
A separate long-running soak test is needed for that purpose.

Executable SHA-256: Cell
`939673383e85161f0dfddd261bf01479ea5ed67866689d6f21e04e8ce0ce7bfc`;
Ghostty `4b30ac9b049cdf9eb75b6d8c7764856c2b882de97c688dce8a1b80916b55271b`.
Raw individual measurements and supplementary RSS observations were retained with the local release evidence, outside the source repository. All benchmark process identities were
scratch-marker scoped and verified absent on completion.

## Next optimisation target

Earlier controlled experiments on the same machine tested snapshot frame
pacing and increasing Darwin PTY successful-read batching from 8 to 32. Both
were rejected after 36 timed valid runs (no robust improvement across the
whole workload). Do not retune these heuristics blindly. Inspect native
symbol-enabled release stacks around the VT ASCII run and scrollback copy,
PTY worker byte movement/allocations and snapshot/present timing:
separate parser-barrier measurements from frame presentation. The bundled
Blood VT parser already has SIMD printable ASCII scans, wide-cell expansion
and batched row updates. The next change should target a measured dominant
function, preserve all protocol semantics and be evaluated against the exact
baseline with alternating pairs and the full existing compatibility/security
suite. If no reproducible improvement, keep the existing runtime.

Build a separate release-symbol candidate using the same pinned toolchain
with `blood build --release --symbols`, sign it ad hoc in an isolated test
bundle and run `scripts/benchmark-terminal.py --profile` on scratch synthetic
input only. Keep those instrumented runs separate from timing comparison.
Profiling/building must not overlap other CPU-intensive tests or soak runs.
A native symbol profile could be followed by separately timed parser/present
instrumentation if the stripped compiler/runtime symbols remain insufficient.
