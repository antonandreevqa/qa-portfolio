**English** · [Русский](ru/architecture.md)

[← Sublustrum beta toolkit](../README.md)

# Architecture

## Goal and scope

A ticket from this toolkit has to be checkable by the studio's technical team without the tester in the room. For every reported problem it provides:

- what the player saw: a video clip with audio and on-screen counters;
- what the game and the hardware did in the same second: every frame, every CPU thread, GPU load, temperatures;
- where the player marked the problem: F12, plus a free-text note;
- which save reproduces it;
- what the game wrote to its log at that moment.

The game is a Unity IL2CPP build without a debug console or a profiler connection. All observation is external: frame presentation events, OS counters, ETW traces, the Unity `Player.log` and the save files.

## Stages

| Stage | Windows | Linux (Framework 16) | Result |
|---|---|---|---|
| 0. Prepare | `Get-Playtest.ps1`, `Start-Session.ps1`, `Snapshot-System.ps1 -Phase start`, `self_check.py` | `linux_steam.py`, `linux_session.py start`, `self_check.py` | `session.json`, `system-start.json`, build id |
| 1. Session | PresentMon (F10), `cpu_overlay.py`, `proc_mon.py`, `log_tail.py`, `save_watch.py`, `audio_loopback.py`, ffmpeg `ddagrab` | MangoHud (F10), `linux_sensors.py`, gpu-screen-recorder | frames, sensors, video, audio, save snapshots, F12 marks |
| 2. Collect | `Collect-Session.ps1` → `redact_log.py`, `Snapshot-System.ps1 -Phase stop` | `linux_session.py stop` (same `redact_log.py`) | `logs/redacted`, `capture.json`, `system-stop.json` |
| 3. Review | `hitches.py`, `audio_hitch.py`, `cut_marks.py`, `review_page.py` | `hitches.py`, `cut_marks.py` | `hitches.json`, clips, `review.html` |
| 4. Isolate | `bench_run.py` / `bench_all.py` → `bench.py` → `bench_report.py` + `etl_stacks`, `bench_reps.py` | `linux_smoke.py` (same scenario, no traces) | variant table, stacks of stalled frames |
| 5. Ticket | `bugs.json`, `validate_bugs.py`, review chain | same | signed-off ticket |
| 6. Report | `build_report.py` | `build_report.py` | HTML report |
| Build smoke | parts in `bench_run.py` | `linux_smoke.py run` | `result.json`, PASS / WARN / FAIL |

Shared code: `frames.py` (stutter rule, frame loading for both PresentMon and MangoHud), `redact_log.py`, `build_report.py`, `cut_marks.py`, `hwmon.py`.

## Session flow on Windows

| Step | Who | What happens |
|---|---|---|
| 1. Open | tester | `Get-Playtest` confirms the build id, `Start-Session` creates the session folder; free disk space is checked (video needs ≥ 30 GB) |
| 2. Before launch | automation | `save_watch.py` starts: the first snapshot is the save state before the session |
| 3. Launch | automation | `steam://rungameid/…`, wait for the game process |
| 4. Ready | tester (borderless full screen) | In order: PresentMon recording (F10) → CPU overlay → audio loopback → ffmpeg. Recording starts when the first video frame appears in ffmpeg's progress file, then the zero point (`clock.json`) and the PIDs of all capture processes (`procs.json`) are saved |
| 5. Play | tester | F12 on a problem (the game keeps running), a note when convenient |
| 6. Stop | automation | F10, a final save snapshot, stop overlay, audio and ffmpeg; remux the video; copy this session's frame logs and F12 screenshots into the session; `Collect-Session` |
| 7. Review | automation | `cut_marks.py`, `hitches.py`, `audio_hitch.py`, `review_page.py` |
| 8. Review by eye | tester | `review.html`: notes for each mark, extra marks, copy to the ticket draft |
| 9. Ticket | tester + reviewers | draft, review, sign-off |

The `01-cold-start` session also measures the cost of recording (see [methods](methods.md#cost-of-recording)). In `09-performance`, ffmpeg is not started.

## Session flow on Linux

1. `linux_steam.py`: read the build id, check AC power, set the `performance` power profile.
2. `linux_session.py start --charter …`: session folder, sensors, screen and audio recording.
3. The tester starts the playtest in Steam, enables MangoHud logging (F10) in the menu, plays the charter and presses F12 on problems.
4. In the menu: F10, quit, then `linux_session.py stop` collects logs, MangoHud frames, screenshots and the kernel journal.
5. `hitches.py`, `cut_marks.py`, `build_report.py`.

## Platform mapping

| What | Windows | Linux |
|---|---|---|
| On-screen counters | PresentMon overlay + `cpu_overlay.py` (separate windows) | MangoHud inside the game (Vulkan layer over DXVK) |
| Every frame | PresentMon, F10 | MangoHud, F10, converted to PresentMon columns |
| Bug mark | Steam screenshot (F12) | Steam screenshot (F12) |
| Video | ffmpeg `ddagrab`, audio separately | gpu-screen-recorder: KMS capture, AV1 (VAAPI), audio in the same file |
| Sensors | LibreHardwareMonitor, PresentMon | `linux_sensors.py` (sysfs, no root) |
| Unity log | `AppData\LocalLow` | `Player.log` in the Proton prefix |
| System before/after | `Snapshot-System.ps1` + Windows event logs | PlayerPrefs from `user.reg`, power, scheduler, Proton, `journalctl -p warning` |
| Screenshot for automation | ffmpeg `ddagrab` | gpu-screen-recorder to PNG, spectacle as a fallback |
| Input for automation | SendInput | ydotool via a system `ydotoold` service |

The MangoHud overlay is drawn in the game's frame, so its cost is part of the measurement. In `09-performance`, the overlay is hidden and the log keeps running. MangoHud has no per-frame CPU/GPU busy time, so stutter cause on Linux is `unknown`.

On the Framework, the CPU and the integrated GPU share one power budget. Numbers taken on battery or in `power-saver` are not comparable, so sessions and smoke runs are allowed only on AC power and in `performance`.

## Tools tried and rejected

| Tool | Why not |
|---|---|
| RTSS / MSI Afterburner | Draw inside the game's frame: a stutter on video could be the counter's cost |
| Intel Arc Control | Heavy, counts frames its own way |
| Console PresentMon next to the PresentMon app | Conflicting ETW sessions |
| HWiNFO64 | Runs elevated, so UIPI blocks automating its window; GPU telemetry is already in PresentMon |
| "Stereo Mix" for audio | Not available on the USB output; WASAPI loopback is used instead |

## Build smoke

A short unattended cycle for a new build id: restore a save → launch → skip the intro → Continue → confirm the right place loaded (reference frame) → measure still / pan / walk → verdict against the baseline. See [methods](methods.md#build-smoke-test) and [scripts](scripts.md#linux_smokepy).
