**English** · [Русский](README.ru.md)

# Sublustrum beta toolkit

[![tests](https://github.com/antonandreevqa/qa-portfolio/actions/workflows/sublustrum-tests.yml/badge.svg)](https://github.com/antonandreevqa/qa-portfolio/actions/workflows/sublustrum-tests.yml)

A test setup I built for the public playtest of the Sublustrum remake, chapter 1. It turns a manual play session into a ticket that a technical team can verify without me: what the player saw, what the game and the hardware were doing in the same second, where the player marked the problem, which save reproduces it, and what the game wrote to its log. On top of that it runs repeatable measurements on a save (settings A/B, ETW traces) and an unattended smoke test of a new build with a PASS / WARN / FAIL verdict against a baseline.

Results (tickets, clips, performance, suggestions) are in [results/](https://antonandreevqa.github.io/qa-portfolio/sublustrum-beta/results/); the studio saw them first. This folder has the method, the charters, the scripts and the tests.

| | |
|---|---|
| Game | Sublustrum remake, chapter 1 (Brickworks Games / HypeTrain), Steam playtest, build 26270926 |
| Engine | Unity 6 (6000.3), IL2CPP, FMOD, D3D11. Windows build; on Linux it runs through Proton |
| Test platforms | Windows 10: Threadripper 3970X, Intel Arc A750, GTX Titan X as a control GPU. CachyOS (KDE Wayland): Framework 16, Ryzen AI 9 HX 370, Radeon 890M |
| Code | Python 3.11+, PowerShell 5.1, C# (.NET 8, TraceProcessor). Script comments are in Russian |

## Pipeline

```mermaid
flowchart LR
  P[0. Prepare<br/>build id, charter, self-check] --> S[1. Session<br/>play + background capture]
  S --> C[2. Collect<br/>logs, redaction]
  C --> R[3. Review<br/>stutters, audio, clips, review page]
  R --> I[4. Isolate<br/>save benchmark, A/B, ETW, second GPU]
  I --> T[5. Ticket<br/>draft, review, human sign-off]
  T --> O[6. Report<br/>HTML]
  B[New build id] --> K[Build smoke<br/>launch, menu, load, measure, verdict]
  K -->|FAIL / WARN| I
```

| Stage | What happens | Output |
|---|---|---|
| 0. Prepare | Read the installed build id from Steam manifests; open a session for one charter; snapshot system state (power plan, HAGS, Game Mode, game settings); self-check of the toolkit | `session.json`, `system-start.json` |
| 1. Session | The tester plays a 45–60 minute [charter](charters/) and presses F12 on anything suspicious. Everything else is recorded in the background | frames, CPU threads, sensors, video, audio, save snapshots, log timing, marks |
| 2. Collect | Copy `Player.log`, redact personal data, snapshot system state again | `logs/redacted`, `capture.json` |
| 3. Review | Detect stutters and attribute them; test stutters against sound onsets; cut a clip and a data package for every mark; one page with video, marks, stutters and saves on a single timeline | `hitches.json`, `clips/`, `review.html` |
| 4. Isolate | Replay a fixed input script on a save, change one variable at a time, repeat in A/B/A/B order, record an ETW trace, repeat on a second GPU | per-phase table, call stacks of stalled frames |
| 5. Ticket | Ticket JSON per [schema](schema/bug.example.json), validated by script | `bugs.json` |
| 6. Report | HTML report built from session files | `reports/<id>.html` |
| Smoke | On every new build id, unattended, ~3 minutes | `result.json`, exit code |

Details: [docs/architecture.md](docs/architecture.md).

## Design principles

- **One time axis.** Every source (frames, video, audio, CPU threads, sensors, log lines, F12 marks, save snapshots) is converted to wall-clock time with a time zone. Sources are joined only by that axis.
- **Nothing is injected into the game on Windows.** No hooks, no RTSS. Overlays are separate windows, so a stutter in the video cannot be caused by a counter. The cost of recording was measured: with ffmpeg screen capture on, p99 frame time moved from 9.07 to 9.39 ms, with no stutters added.
- **Scripts move numbers, people judge.** LLMs help draft and review ticket text, but every number in a ticket or report is copied by a script from session files. Only a ticket signed off by a human goes into a report.
- **One variable at a time.** Measurements on a save change exactly one setting, run repeats in A/B/A/B order against drift (heat, shader cache), and check the result on a second GPU.
- **Raw data stays on the machine.** Only redacted logs and summaries leave it. See [privacy](#privacy).

## What it captures

| Signal | Windows | Linux (Proton) |
|---|---|---|
| Every frame | PresentMon 2.6 (frame time, CPU/GPU busy, telemetry) | MangoHud, converted to PresentMon columns |
| CPU per thread | `cpu_overlay.py`: all 64 threads every 0.5 s + overlay window | `linux_sensors.py` (sysfs, no root) |
| Game process | `proc_mon.py`: CPU, memory, page faults, disk, VRAM, top threads by name, background processes | `linux_sensors.py` |
| Temperatures | LibreHardwareMonitor CSV | `linux_sensors.py` |
| Video | ffmpeg `ddagrab`, variable frame rate up to 144 fps, AV1 | gpu-screen-recorder, AV1 + audio |
| Audio | WASAPI loopback to PCM (`audio_loopback.py`) | in the same video file |
| Game log | `log_tail.py`: wall-clock time per line, sound and exception counters | `Player.log` from the Proton prefix |
| Saves | `save_watch.py`: a full copy of the save set after every write | — |
| Bug marks | Steam screenshot on F12 | Steam screenshot on F12 |
| System state | registry, power plan, Windows event logs | PlayerPrefs from the prefix, power profile, `journalctl -p warning` |

A clip for a mark is cut without re-encoding (video stream copy, PCM audio). Measured audio/video sync is within 4 ms.

## Stutter rule

A stutter is a frame longer than **max(25 ms, 3 × median frame time)**. The rule is defined once, in [`scripts/frames.py`](scripts/frames.py). Only the way the median is taken differs:

| | Median | Unit | Used by |
|---|---|---|---|
| Session | rolling, 240-frame blocks with 240 frames of context on each side (scenes and load change during an hour of play) | events: stutters closer than 1 s are merged; an event with a frame over 500 ms counts as loading | `hitches.py`, `audio_hitch.py` |
| Measurement phase | one per phase, 1 s trimmed from each edge (log start time is known to 1 s) | stutter frames per minute of frame time | `bench_report.py`, `bench_reps.py`, `linux_smoke.py` |

Every stutter is attributed to `cpu` or `gpu` (busy at least 60 % of the frame), `pso` (shader compile, D3D12 only) or `wait`. Because tickets, benchmark tables and the smoke test use the same code, their numbers are comparable, including Windows against Linux. A test checks that the same frames give the same numbers through MangoHud and through PresentMon. Method details: [docs/methods.md](docs/methods.md).

## Isolation on a save

Instead of replaying the game by hand, `bench_run.py` restores a save set, writes one variant of the graphics settings into PlayerPrefs while the game is closed, and launches the game through Steam. It then skips the intro, recognises the main menu by the outline of its labels, clicks Continue, and confirms the right place loaded by comparing the frame to a reference. Each repeat runs a 60 s script: `still` for 20 s, a camera `pan` right and back for 20 s, and a `walk` for 20 s. Input goes through SendInput and is identical on every run. The last repeat records a WPR trace: CPU sampling at 1 kHz with stacks, context switches and GPU events. [`tools/etl_stacks`](tools/etl_stacks/) is a C# TraceProcessor tool. It aligns CPU samples with Present events on one timeline and compares leaf functions and call chains in stalled frames against normal frames. `bench_reps.py` prints the per-repeat, per-phase table.

## Build smoke test (Linux)

`linux_smoke.py run` answers one question without a person: did this build get worse on this machine?

1. **Preconditions.** Input daemon, tools, playtest installed, reference frames, AC power, `performance` power profile. If any is missing: exit 3.
2. **Save.** Restore a known save set into the Proton prefix.
3. **Launch.** Start the game through Steam and wait for the process: up to 120 s.
4. **Menu.** Skip the intro and recognise the main menu by edge correlation in configured screen regions: up to 300 s.
5. **Load.** Press Continue, then compare the frame with the reference on a 192×120 grid.
6. **Measure.** Run still / pan / walk with MangoHud logging.
7. **Verdict.** Compare each phase with the baseline for this save.

| | FAIL | WARN |
|---|---|---|
| Average FPS | 15 %+ lower | 7.5 %+ lower |
| 1 % low | 25 %+ lower | 12.5 %+ lower |
| Stutter frames per minute | > max(1.5 × baseline, baseline + 10) | > max(1.25 × baseline, baseline + 5) |
| Game | crashed during the run | — |
| Player.log | an exception that is not in the baseline | — |

The verdict is also the exit code, so the smoke test can gate a pipeline: 0 PASS, 2 WARN, 1 FAIL, 3 the run is invalid. Thresholds are wider than the spread between repeats of the same variant, so one repeat catches large regressions. For small ones, use `--reps 2` or more, or a full benchmark. A failed menu or load step saves a screenshot.

## Ticket

A ticket is a JSON object, see [schema/bug.example.json](schema/bug.example.json):

- conditions of the run: build, language, preset, upscaler, resolution, audio output;
- `steps`, with the conditions in the first step;
- separate `expected` and `actual`;
- severity: `blocker` / `major` / `minor` / `trivial` / `note`;
- a coverage aspect from [aspects.json](aspects.json);
- evidence paths relative to the session;
- `regression_of`, when the ticket checks a fix the studio announced, see [charters/00-regressions.md](charters/00-regressions.md);
- reviewer outputs;
- a boolean human sign-off.

[`validate_bugs.py`](scripts/validate_bugs.py) enforces the rules. It also rejects a sign-off that has no recorded gate review.

Evidence for a ticket: the clip of the mark, the frames and CPU threads for the clip window, the screenshot, the save snapshot taken before the mark, and the relevant lines of the redacted log.

## Tests

```bash
cd sublustrum-beta
python3 -m unittest discover -s tests -v   # 18 tests: no game, no network, no hardware
python3 scripts/self_check.py              # log redaction and report build in a temp folder
```

`tests/make_fixtures.py` generates deterministic fixtures with stutters at known positions. The expected outputs in `tests/expected` were recorded from the code before the stutter rule moved into `frames.py`, and the refactored code matches them byte for byte. The tests cover:

- session analysis and the benchmark report;
- stutter and sound-onset correlation;
- equal numbers from MangoHud and PresentMon on the same frames;
- smoke verdicts;
- ticket rules.

Changing the threshold factor from 3 to 2 fails three tests. CI runs on Python 3.11 and 3.12: [`.github/workflows/sublustrum-tests.yml`](../.github/workflows/sublustrum-tests.yml).

## Privacy

- The log is redacted before it leaves the machine: user profile paths, user and computer names, SteamID64 and e-mail addresses. Exception text is kept. Redaction counters are stored next to the log.
- Session metadata has no computer or user name. Game settings are exported without identifiers.
- Raw logs, videos, sessions and reports are git-ignored and kept outside the repository.
- On Linux, automated input goes through a system `ydotoold` service with a user-owned socket. The user is not added to the `input` group, because that group can read every keyboard.
- Reports contain defects and steps, not puzzle solutions.

## Layout

```
charters/          test charters 01–10 and 00-regressions (studio fixes → charters)
aspects.json       coverage aspects and the charters that cover them
schema/            ticket example
scripts/           capture, collection, review, benchmark, smoke, report (reference: docs/scripts.md)
  frames.py          stutter rule and frame statistics shared by all scripts
  linux_smoke.py     build smoke test; smoke_linux.json is its configuration
  validate_bugs.py   ticket validation
tools/etl_stacks/  ETW trace → stacks of stalled frames (C#)
tests/             fixtures, expected outputs, unit tests
docs/              architecture, methods, script reference, data formats
```

| Document | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Stages, session flow on Windows and Linux, platform mapping, tools tried and rejected |
| [docs/methods.md](docs/methods.md) | Recording cost, stutter detection, sound correlation, save benchmark, ETW, control hardware, smoke |
| [docs/scripts.md](docs/scripts.md) | Every script: when it runs, input, output, exit codes |
| [docs/data.md](docs/data.md) | Session folder, file formats, timing accuracy, data volumes |
