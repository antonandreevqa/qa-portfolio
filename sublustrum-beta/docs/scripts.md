**English** · [Русский](ru/scripts.md)

[← Sublustrum beta toolkit](../README.md)

# Script reference

All scripts are in `scripts/`. Python 3.11+, standard library unless noted: `psutil` for CPU threads, `PyAudioWPatch` for WASAPI loopback, `numpy` for audio analysis and smoke image matching. The docstring at the top of each file lists every option.

## Windows and shared

| Script | When | Input | Output |
|---|---|---|---|
| `Get-Playtest.ps1` | before a session | Steam libraries, app manifests | build id of the playtest (Steam may have updated it) |
| `Start-Session.ps1` | before a session | charter, language, preset, upscaler, resolution, audio output, build id | `sessions\<id>\session.json` (hardware without computer or user name), empty `bugs.json` |
| `save_watch.py` | before launch, until stop | save folder | `saves\HHMMSS\`: the full set after every save the game writes; `saves\index.jsonl` |
| `cpu_overlay.py` | recording start | `psutil`, latest LibreHardwareMonitor CSV | 8×8 thread grid window in the top-right corner; `video\cpu-threads.csv` every 0.5 s |
| `audio_loopback.py` | recording start | default output device (loopback) | `audio.pcm` (s16le, 48 kHz, stereo) + `audio.json` |
| ffmpeg | recording start | desktop (`ddagrab`) | `session.mkv`, `progress.txt`; video zero point in `video\clock.json` |
| `Collect-Session.ps1` → `redact_log.py` | after stop | `Player.log` from LocalLow | `logs\raw\` (never leaves the machine), `logs\redacted\`, `capture.json` |
| `Snapshot-System.ps1` | start and stop | registry, powercfg, Windows event logs | `system-start.json`, `system-stop.json`: game settings without identifiers, power plan, HAGS, Game Mode, GPU and memory, Windows events without text |
| `proc_mon.py` | before launch, until stop | game process, GPU counters (PDH) | `video\proc.csv`, `video\threads.csv`, `video\bg.csv` |
| `log_tail.py` | before launch, until stop | `Player.log` as it is written | `video\logtimes.csv`: wall-clock time per line number, sound and exception line counts |
| `cut_marks.py` | review | marks, `clock.json`, frames, CPU threads, audio, save index | `video\clips\mNN.mkv` (video stream copy, PCM audio, no re-encode; sync ≤ 4 ms), `mNN.pmcap.csv`, `mNN.cpu.csv`, `index.json` |
| `hitches.py` | review | frames, CPU threads, marks, `procs.json` | `video\hitches.json`: events, causes, baseline windows |
| `audio_hitch.py` | review | frames, `audio.pcm`, marks | `video\audio_hitch.json`: stutters vs sound onsets |
| `review_page.py` | review | all of the above | `review.mp4` (video + audio), `review.html` |
| `bench_prefs.py` + `bench_variants.json` | benchmark, game closed | PlayerPrefs registry key | writes a settings variant; backup and restore |
| `bench_run.py`, `bench_all.py` | benchmark | save set, variants | launch, menu, Continue, load check, then `bench.py`; all variants in A/B order |
| `bench.py` | benchmark | game on a save | `bench\<variant>\phases.jsonl`, `pmcap-*.csv`, `repN.etl` |
| `bench_report.py` → `tools\etl_stacks` | after a benchmark | `bench\*` | `repN.stacks.csv`, `repN.stacks.presents.csv`, `bench\report.md`, `report.json` |
| `bench_reps.py` | after a benchmark | `bench\*` | table by repeat and phase |
| `game_ui.py` | used by bench | screen captures | menu recognition by outlines, load check against a reference |
| `build_report.py` | report | `session.json`, `bugs.json`, `capture.json` | HTML report; only signed-off tickets are listed as findings |
| `self_check.py` | after changes | — | redaction and report build in a temp folder |
| `Install-LHM.ps1` | once, elevated | LibreHardwareMonitor archive, PawnIO driver | install, config (web server off), logon task |
| `Install-WprTasks.ps1` | once, elevated | — | scheduled tasks to start, stop and cancel WPR without UAC |
| `start_session.py`, `collect_session.py`, `hw_probe.py`, `hwmon.py` | macOS | `macmon` | laptop sensors into `hw.jsonl`, summary `hw_summary.json`; `hwmon.py` also summarises Linux sensors |

## Shared modules and checks

| File | What |
|---|---|
| `frames.py` | The stutter rule for every script: frame loading (PresentMon, and MangoHud in PresentMon columns), `threshold`, `rolling_hitches` (session), `window_stats` (phase), `merge_events`, `phase_window`. Threshold constants exist only here |
| `validate_bugs.py` | `bugs.json` rules: id format and uniqueness, aspect, severity, non-empty steps, expected ≠ actual, boolean sign-off, evidence files exist inside the session, no sign-off without a gate review. `python3 scripts/validate_bugs.py sessions/<id> [--no-files]`; exit 1 on errors |
| `tests/test_pack.py` | 18 unit tests on fixtures from `tests/make_fixtures.py` with expected outputs in `tests/expected` |

## Linux

| Script | When | Input | Output |
|---|---|---|---|
| `linux_setup.py` | once, Steam closed | — | MangoHud config, video folder, Proton and launch options for the playtest (backups `*.bak-sublustrum`) |
| `linux_steam.py` | before a session | Steam libraries, `appmanifest`, `config.vdf` | build id, Proton, launch options; exit 3 if the playtest is missing |
| `linux_session.py start` | before a session | charter, language, preset, audio output | `session.json`, `system-start.json`, `hw.jsonl`, screen recording, `video/clock.json` |
| `linux_session.py stop` | after a session | Proton prefix, MangoHud logs, Steam screenshots, journalctl | `logs/raw`, `logs/redacted`, `video/pmcap-mangohud-*.csv`, `shots/`, `video/marks.jsonl`, `system-stop.json` |
| `linux_sensors.py` | background | sysfs, `/proc` | `hw.jsonl`, no root |
| `linux_smoke.py` | every new build id | `sessions/smoke-ref/` (references, saves, baseline), `smoke_linux.json` | `sessions/smoke-<time>/result.json`, `shot-*.png`, frames, log |

### `linux_smoke.py`

| Command | What it does |
|---|---|
| `check` | Checks ydotool, gpu-screen-recorder, ffmpeg, mangohud, numpy, the playtest, the save folder, references and power. Starts nothing |
| `ref menu` / `ref loaded` | After 3 s, captures the reference frame of the main menu or of the loaded spot |
| `save NAME` | Copies the current save set from the prefix into `smoke-ref/saves/NAME` |
| `click X Y`, `key NAME` | Input test after 3 s |
| `run [--save NAME] [--baseline] [--reps N]` | Full run. `--baseline` stores the result as the baseline for this save |

Configuration (`smoke_linux.json`):

| Key | Meaning |
|---|---|
| `continue_xy` | Screen point of Continue |
| `continue_key` | Key that triggers Continue, if the menu accepts one; then no click is needed |
| `menu_boxes` | Menu recognition regions, as fractions of the screen |
| `loaded_max_diff` | Maximum mean difference from the loaded reference, 0–255 |
| `settle_s` | Wait after loading before measuring, seconds |
| `phase_s` | Length of each phase, seconds |
| `pan_px` | Total mouse travel for the pan phase, pixels |

## C# tools

`tools/etl_stacks` parses an `.etl` trace without WPA, using TraceProcessor 1.12. CPU samples with stacks and Present events share one timeline. Build it with the .NET 8 SDK. It is called from `bench_report.py`.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success / smoke PASS |
| 1 | A step failed (window did not appear, menu not recognised) / smoke FAIL |
| 2 | No input data / smoke WARN |
| 3 | Run invalid or precondition not met: no playtest, no frames in the capture, log not found |
