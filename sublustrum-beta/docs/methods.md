**English** · [Русский](ru/methods.md)

[← Sublustrum beta toolkit](../README.md)

# Methods

## Cost of recording

Measured in the first session: one spot, camera still, 30 s each.

| | p99 frame time | 1 % low | Stutters |
|---|---|---|---|
| Without ffmpeg | 9.07 ms | 103.9 FPS | 0 |
| With ffmpeg | 9.39 ms | 97.3 FPS | 0 |

Screen recording adds no stutters. A Steam screenshot (F12) does produce long frames, up to 250 ms on 9 of 20 presses, so stutter events within ±1 s of an F12 mark are excluded.

## Stutter rule (`frames.py`)

A stutter is a frame longer than max(25 ms, 3 × median frame time). Constants and code live only in `scripts/frames.py`. The 25 ms floor keeps high-FPS noise out, and the 3 × median term keeps a heavy scene from flooding the count.

| | Median | What is counted | Used by |
|---|---|---|---|
| Session | rolling: blocks of 240 frames, median over 240 frames of context on each side | events: stutters closer than 1 s form one event; an event with a frame over 500 ms is `load` | `hitches.py`, `audio_hitch.py` |
| Measurement phase | one per phase, 1 s trimmed from each edge | stutter frames per minute; duration is the sum of frame times | `bench_report.py`, `bench_reps.py`, `linux_smoke.py` |

During a session the scene and load change, so one median for an hour of play would set the threshold too low in light scenes and too high in heavy ones. Inside a measurement phase the conditions are constant, and frames from the neighbouring phase must not move the threshold.

The rule used to be duplicated in four scripts, and the smoke test counted events instead of frames. Moving it into `frames.py` was checked against expected outputs recorded from the old code: `hitches.py`, `bench_report.py`, `bench_reps.py` and `audio_hitch.hitch_times` match byte for byte.

## Session stutters (`hitches.py`)

**Cause of a frame:**

- `pso`: shader compile (PresentMon PSO columns; D3D12 only);
- `cpu`: `MsCPUBusy` ≥ 60 % of the frame;
- `gpu`: `MsGPUBusy` ≥ 60 %;
- otherwise `wait`; `unknown` for MangoHud.

Each event gets the nearest CPU-thread sample and the marks around it. The summary has FPS, percentiles, 1 % low, counts over 25 / 50 / 100 ms, events by cause and by worst frame, and statistics for the baseline windows listed in `procs.json` (the with/without-recording comparison).

## Stutters and sound (`audio_hitch.py`)

Question: do stutters cluster around the start of sounds? For example, a sound play call that logs a stack trace every time.

1. **Sound onsets.** Spectral flux on 10 ms windows; threshold "median + 12 · MAD" over ±1 s; at most one onset per 50 ms.
2. **Statistic.** The share of stutter events with an onset within ±200 ms, for all stutters and per group (25–50 ms, 50–100 ms, over 100 ms).
3. **Null model.** The same stutter moments shifted circularly by a random ±5–120 s, 1000 times; p = (number of shifts with a share ≥ observed + 1) / 1001. Circular shifts keep the clustering of both series, which a uniform shuffle would destroy.
4. **Extra views.** A histogram of "onset minus stutter" offsets in 50 ms bins, and the stutter rate by quartile of sound density.

Limits: the correlation cannot tell "logging on play" from "work done at the moment of the event". The threshold `k` was tuned. At k = 4 there are about 200 onsets a minute and the test cannot tell anything apart.

## Benchmark on a save

A repeatable experiment instead of play: one save, one input script, one variable changed.

1. **Prepare.** The save set for the target spot is copied into the session. Before every launch it is restored into the game folder and extra slots are removed. The settings variant is written into the PlayerPrefs registry key while the game is closed (`bench_prefs.py`, `bench_variants.json`: `base` holds the full set, other variants only the differences). The original settings are backed up and restored.
2. **Launch and navigation.** Steam `-applaunch`. The intro is skipped by holding the right mouse button. The main menu is recognised by the outline of its labels: correlation of brightness gradients in two regions is about 0.99 on the menu and about 0 elsewhere. The menu background differs on every launch, so outlines are compared, not pixels. Continue is a click. Loading is confirmed when the mean brightness difference from the reference on a 192×108 grid is below 35.
3. **Script** (60 s per repeat): `still` for 20 s; `pan` for 20 s, turning right in equal steps and back; `walk` for 20 s, W 2 s / S 2 s. SendInput, identical on every run.
4. **Recording.** PresentMon via F10, with a check that the file appeared. The PresentMon app is restarted before every game launch because it loses its target after a restart. After the run the CSV must have more than 100 frames, otherwise exit 3. WPR records on the last repeat.
5. **Summary.** Per phase, with 1 s trimmed from each edge: average FPS, p99, 1 % low, worst frame, stutter frames per minute, CPU busy and GPU busy.
6. **Order.** Pairs of variants run A/B/A/B so that drift (heat, shader cache) is not mistaken for an effect.

## ETW traces and stacks

WPR records:

- CPU sampling at 1 kHz with stacks;
- context switches;
- GPU events, including DXGI Present;
- disk activity.

WPR needs elevation. It runs through scheduled tasks (`Install-WprTasks.ps1`), so no UAC prompt interrupts the run.

`tools/etl_stacks` (C#, TraceProcessor) takes frame boundaries from the Present events of the same trace. Samples and frames therefore share one timeline. A stalled frame is an interval over max(25 ms, 3 × median). For the thread with the most samples in stalled frames, the tool compares leaf functions and call chains against normal frames. Symbols come from the Microsoft and Unity symbol servers, and only modules of the game process are loaded.

Limit: PresentMon has PSO columns only for D3D12. On D3D11 they are always 0, so the absence of shader compilation cannot be shown from them. It can be shown only from stacks.

## Control hardware

The same machine, script and save, with one component changed: the graphics card (Intel Arc A750 vs NVIDIA GTX Titan X). This answers "is it the game or the graphics stack". It cannot separate a vendor's card from that vendor's driver.

## Build smoke test

Goal: in about 3 minutes and without a person, answer "did this build get worse on this machine".

| Step | How | Failure |
|---|---|---|
| Preconditions | `check`: tools, ydotoold, playtest, references, AC power, `performance` profile | exit 3 |
| Save | restore the set from `smoke-ref/saves/<name>` into the prefix | exit 3 if missing |
| Launch | `steam://rungameid/…`, wait for the process ≤ 120 s | FAIL |
| Menu | hold the right mouse button; outline recognition in `menu_boxes` on a 960×600 grid ≤ 300 s | FAIL + `shot-menu-fail.png` |
| Load | Continue by key or click, up to 4 tries until the menu is gone; mean difference from `ref-loaded` on a 192×120 grid < `loaded_max_diff`, ≤ 120 s | FAIL + `shot-load-fail.png` |
| Measure | MangoHud F10 → still / pan / walk → F10 | exit 3 if fewer than 100 frames |
| Verdict | compare with `baseline-<name>.json` | see below |

Thresholds against the baseline, per phase:

| | FAIL | WARN |
|---|---|---|
| Average FPS | 15 %+ lower | 7.5 %+ lower |
| 1 % low | 25 %+ lower | 12.5 %+ lower |
| Stutter frames per minute | > max(1.5 × base, base + 10) | > max(1.25 × base, base + 5) |
| Game | crashed during the run | — |
| Player.log | an exception not present in the baseline | — |

The absolute term (+10, +5) keeps a nearly clean phase from failing on a couple of extra stutters. The thresholds are wider than the spread between repeats of one variant observed on Windows. A single smoke repeat therefore catches large regressions, not small ones. For small regressions, use `--reps 2` or more and a full benchmark.
