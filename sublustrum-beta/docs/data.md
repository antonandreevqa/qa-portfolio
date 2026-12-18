**English** · [Русский](ru/data.md)

[← Sublustrum beta toolkit](../README.md)

# Data

## One time axis

| Source | How wall-clock time is obtained | Accuracy |
|---|---|---|
| PresentMon | recording start from the file name (`YYMMDD-HHMMSS`) + `TimeInSeconds` of the frame | offset of the whole file to 1 s; microseconds within the file |
| Video | `started_at` = the moment `progress.txt` first shows `frame>0`, minus `out_time_us` | tens of milliseconds |
| Audio | `started_at` when the stream opens, position = samples / 48 000. If there is no sound for more than 200 ms, silence is written so the file does not fall behind the clock | tens of milliseconds |
| CPU threads | timestamp of each row | 0.5 s sampling step |
| LibreHardwareMonitor | timestamp of each row | 1 s |
| F12 mark | `LastWriteTime` of the screenshot | milliseconds |
| Text note | time the note arrived | 10–40 s after the moment |
| Saves | snapshot time | about 3 s after the game writes (1 s polling + 2 s of quiet) |

Clip windows: F12 from −30 to +10 s, a text note from −60 to 0 s.

On Linux, the MangoHud log start comes from its file name (`YYYY-MM-DD_HH-MM-SS`, to 1 s) plus the `elapsed` time of each frame in nanoseconds. Because file start times are known only to the second, measurement phases are trimmed by 1 s at each edge on both platforms.

## Session folder `sessions/<id>/` (not in git)

```
session.json           session parameters and hardware (no computer or user name)
bugs.json              tickets per schema/bug.example.json
capture.json           collected logs, redaction counters
review.html            review page
logs/raw/              raw Player.log, local only
logs/redacted/         log without user paths, SteamID and e-mail
shots/f12-HHMMSS.jpg   F12 screenshots
saves/index.jsonl      save snapshot journal
saves/HHMMSS/          full set of save files at that moment
video/clock.json       video and audio paths, video zero point, ffmpeg PID
video/procs.json       PIDs of capture processes, baseline windows
video/marks.jsonl      marks {source, wall, shot, text}
video/pmcap-*.csv      PresentMon frames
video/cpu-threads.csv  64 threads: max / avg / over 90 % / busiest thread, Tctl, CCD max
video/proc.csv         game process: CPU, memory, page faults, disk, VRAM (game and whole card)
video/threads.csv      8 busiest game threads by name, main thread flagged
video/bg.csv           background processes above 1 % of a core, every 5 s
video/logtimes.csv     wall-clock time of Player.log lines (line numbers, sound, exceptions)
system-start.json, system-stop.json   game settings and system state; Windows events
bench/<variant>/       phases.jsonl, pmcap, repN.etl, repN.stacks*.csv; bench/report.md
video/hitches.json     stutter events and summary
video/audio_hitch.json stutters vs sound onsets
video/clips/mNN.mkv        clip: video stream copy from a keyframe, PCM audio
video/clips/mNN.pmcap.csv  frames for the mark window, with a WallTime column
video/clips/mNN.cpu.csv    CPU threads for the mark window
video/clips/index.json     windows, frame and thread summaries, link to the save snapshot
```

Outside the repository (a separate data disk): the full video, `audio.pcm` + `audio.json`, the ffmpeg progress log and `review.mp4`.

### Volumes (one 55-minute session)

| What | Size |
|---|---|
| Video, H.264 at 30 fps (first sessions) | ~0.8 GB/h; the current AV1 at up to 144 fps is larger |
| Audio, PCM | ~0.7 GB/h |
| PresentMon frames | ~0.2 GB/h |
| `review.mp4` | ~0.9 GB/h |

### What goes into a ticket

- the clip `video/clips/mNN.mkv`;
- `mNN.pmcap.csv` and `mNN.cpu.csv`;
- the screenshot `shots/f12-….jpg`;
- the save snapshot `saves/HHMMSS/` taken before the mark;
- the relevant lines of `logs/redacted`.

The full video is never attached.

### Linux differences

```
video/mangohud-*.csv          original MangoHud log
video/pmcap-mangohud-*.csv    the same log in PresentMon columns: TimeInSeconds, MsBetweenPresents, FPS,
                              + cpu_load, gpu_load, cpu_temp, gpu_temp, gpu_core_clock, gpu_power, cpu_power,
                                gpu_vram_used, ram_used, swap_used, process_rss (whatever the log has)
hw.jsonl, hw_summary.json     linux_sensors.py samples and their summary
system-stop.json              + journalctl -p warning for the session, with flags (amdgpu reset, page fault, OOM, coredump)
screen.mkv                    AV1 video + Opus audio, ~0.5–1 GB/h, outside the repository
```

### Smoke run: `sessions/smoke-<YYYYMMDD-HHMMSS>/`

```
result.json      build id, power, GPU, screen, save, step timings (process, menu, load),
                 similarity to the loaded reference, still/pan/walk phases from frames.window_stats
                 (fps, low1_fps, p99_ms, max_ms, hitches_per_min), exceptions from the log,
                 verdict with reasons, baseline reference
phases.jsonl     {rep, phase, start, end}
shot-menu.png, shot-loaded.png, shot-end.png   step frames; shot-*-fail.png on failure
video/           MangoHud log and its PresentMon-column copy
logs/Player.log  redacted log of the run
```

`sessions/smoke-ref/` holds `ref-menu.png`, `ref-loaded.png`, `saves/<name>/` and `baseline-<name>.json`.

## Ticket: `bugs.json`

An array of objects as in [schema/bug.example.json](../schema/bug.example.json).

| Field | Type | Rule |
|---|---|---|
| `id` | string | `SL-001` onwards, numbered across the whole beta |
| `aspect` | string | an id from [aspects.json](../aspects.json) |
| `title` | string | non-empty |
| `severity` | string | `blocker`, `major`, `minor`, `trivial`, `note` |
| `build`, `language`, `preset`, `dlss`, `resolution`, `audio_out` | strings | run conditions |
| `steps` | array of strings | the first step states language, preset, upscaler, resolution, audio |
| `expected`, `actual` | strings | separate, must differ |
| `evidence` | array | paths relative to the session folder; must exist |
| `regression_of` | string | empty, or an item from [00-regressions](../charters/00-regressions.md) |
| `anton_yes` | boolean | human sign-off; only a boolean `true` counts, the string `"yes"` does not |
| `reviews` | object | outputs of the review passes: log events, draft, "bug or by design", gate, long-context log read. A sign-off without a gate review is rejected |

## Charters and aspects

11 files in [charters/](../charters/): `00-regressions` maps the studio's announced fixes to charters and is not a session; `01-cold-start` to `10-stability` are sessions. [aspects.json](../aspects.json) links 13 coverage aspects to charters.
