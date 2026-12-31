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

## Symbol-enabled diagnosis

A separately signed build of the same release-optimised build22 source used
Blood's `--release --symbols` option. A two-second native wall-clock sample
resolved 1,243 main-thread stacks. The principal identifiable active paths
were VT `feed_active` (101 leaf observations), dirty-row
`SnapshotPageChunk.fill` (76) and scrolling `screen_scroll_up_ext` (33).
The PTY output-copy path had only 18 inclusive observations; numerous other
threads were blocked in kernel read/poll or AppKit event waits. These counts
overlap and are not a CPU utilisation or GPU frame-time measurement.

The evidence points to native VT parsing and dirty-row snapshot construction,
not a straightforward safe buffer-copy improvement. Retain the proven runtime:
earlier timing and read-batching experiments did not improve overall
performance. A future targeted change should distinguish parser-only from
PTY and presentation workloads, preserve wide/combining characters, alternate
screen, selection/links, synchronised output and bounded scrollback, and
repeat paired measurements before adoption. The symbolized profile and raw
results were retained with the local release evidence.

## Final build 23 comparison

After adding packaging and broker hardening, six complete rotating triplets
(18 valid samples, zero failures) compared the final signed build 23, the
exact build 22 signed baseline, and Ghostty 1.4.0 on the same Mac, with the
same 100 × 30 grid, 10,000 scrollback lines and sustained workloads. The
build 23 executable was not instrumented or symbolized for this comparison.

| Metric (median) | Cell 23 | Cell 22 | Ghostty |
|---|---:|---:|---:|
| Launch to first DSR, ms | 294.1 | 267.6 | 296.4 |
| Idle terminal-app RSS, MiB | 97.20 | 97.05 | 110.39 |
| Short plain output, MiB/s | 85.84 | 74.87 | 138.52 |
| Short ANSI output, MiB/s | 103.62 | 106.72 | 137.87 |
| Sustained plain, MiB/s | 152.90 | 159.48 | 250.28 |
| Sustained ANSI, MiB/s | 170.38 | 182.81 | 286.45 |
| Synthetic PTY roundtrip median, ms | 0.0677 | 0.0566 | 0.0682 |
| Synthetic PTY roundtrip p95, ms | 0.1104 | 0.1026 | 0.0932 |

Within each triplet, the median relative build 23/build 22 results were:
startup +7.0% (four of six slower), idle RSS +0.24%, short plain throughput
+14.7% (five of six better), short ANSI throughput +1.2%, sustained plain
throughput -3.38% (five of six slower; range -27% to +27%), sustained ANSI
+0.09%, and synthetic roundtrip median +14.0% (roughly 0.008 ms paired).
The absolute launch median shifted by 26.5 ms. These variations and possible
modest regressions deserve subsequent controlled investigation; they do
not establish causation or a proven runtime speed gain for build 23.
The release focuses on security, lifecycle reliability and portability.

Cell 23 retains about 12% lower idle RSS than Ghostty, similar measured launch
and synthetic median roundtrip times, and a substantial sustained bulk-output
gap. All six triplets showed lower idle RSS and lower sustained throughput
for Cell than Ghostty. These observations are not a claim of a fully faster
terminal or human-perceived input latency.

The final build 23 executable SHA-256 is
`bd201becf0b199e7a0c29aee44f23013bdb5fe73bfa69b9d2d77d17c11c6e596`.
Raw individual triplet observations were retained with the release evidence,
outside the source repo.

## Targeted VT optimisation trials (31 December 2026)

Two independent, narrow changes were tested against the exact signed build23
baseline (`6a37921`) after symbol-enabled profiling identified the VT parser
and dirty-row snapshot paths. Both were rejected; no experimental runtime
code was retained.

- **Snapshot ASCII row construction:** accumulated cell validation bits while
  narrowing bytes, instead of branching on each cell. A native equivalence
  test covers every row length 0–512, invalid-cell positions, and disallowed
  bits. Passed; sustained plain throughput fell in all six paired rounds.
- **Parser printable ASCII scan:** deferred lane bitmask construction for a
  32-byte SIMD block until a non-printable byte was detected. All 8,192
  byte/lane combinations and the upstream full state/chunk equivalence test
  passed. Throughput did not improve consistently and synthetic latency
  trended worse.

Each trial used six rotating triplets against the signed build23 baseline and
Ghostty 1.4.0. All **36 timed samples were valid**; no failed or unmatched rounds.
Same Apple Silicon Mac, 100 × 30 PTY grid, Menlo 13pt, 10,000 scrollback lines
and 25 sustained repeats as above. Positive throughput deltas and negative
latency/RSS deltas are favourable. Percentage figures below are median paired
ratios versus build23, not ratios of independent medians.

| Metric | Snapshot trial | Parser trial |
|---|---:|---:|
| Short plain throughput | +1.87% | -4.77% |
| Short ANSI throughput | -4.94% | -1.62% |
| Sustained plain throughput | -2.98% (0/6 better) | -0.21% (3/6 better) |
| Sustained ANSI throughput | -0.05% | +1.08% |
| Synthetic TUI median response | -8.41% (3/6 better) | +14.35% (1/6 better) |
| Idle RSS | +0.05% | +0.10% |

These results do not establish a causal performance gain or regressions in
human-perceptible responsiveness. The measurements are PTY/VT cursor-report
barriers, not GPU frame-present latency. Raw trial reports, signed executable
hashes, build/test logs and experimental source were retained in separate
local evidence, not in the production source tree. All scratch benchmark
processes exited. Preserve the tested runtime; future work should instrument
parser-only, snapshot construction and actual frame presentation separately
before attempting further changes.
