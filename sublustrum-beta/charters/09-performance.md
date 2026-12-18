**English** · [Русский](ru/09-performance.md)

# 09 — Performance

**Mission:** Explore frame rate, frame time and audio output across the lowest and highest presets, an upscaler and two audio outputs, using PresentMon at a fixed spot and a fixed walk, to discover frame-time problems and output-dependent audio loss.

| | |
|---|---|
| **Timebox** | 45 min (4 runs) |
| **Coverage aspects** | `performance` |
| **Related studio fixes** | — |

The Steam store page describes minimum specs as 720p at about 30 fps and recommended as 1080p at about 60 fps. That is the store's wording, not a result of these runs, and it is not used as `expected` in a ticket unless the measurement method is stated.

## Setup

- Build 26270926. Test rig GPU: Intel Arc A750 — no DLSS, so DLSS is always off.
- Session opened with `Start-Session.ps1 -Charter 09-performance`; GPU name is recorded in `session.json`.
- **One measurement tool for the whole session:** PresentMon 2.6 overlay (four lines) with CSV capture on a hotkey. Steam overlay, RTSS, Afterburner and Arc Control stay off.
- No video recording in this charter.
- The session scripts do not measure frame rate. Only what is written into `fps_note` and `hitch_note` reaches the report; empty fields are reported as "not measured".

## Areas and heuristics

Per run:

1. Start PresentMon capture for this run and stop it afterwards: one run, one `pmcap-*.csv` file.
2. **Static:** stand at the same spot in the house, camera facing the same way, 20 s without moving. In `fps_note`: preset, upscaler, resolution, headphones or speakers, Displayed FPS and Frame Time. If the counter fluctuated, give the range, not one number.
3. **Walk:** walk from the door to the far wall of the same room. On a visible hitch press F12 (the Steam screenshot gives the exact time) and in `hitch_note` record the position and preset, marked "by eye" or "by PresentMon".

Between runs, change exactly one setting in the menu. Each run is a new line in `fps_note`.

| Run | Preset | Upscaler | Resolution | Audio |
|---|---|---|---|---|
| 1 | lowest menu option (exact name) | off | 1280×720, if available | headphones |
| 2 | highest menu option (exact name) | off | 1920×1080 | headphones |
| 3 | same highest | XeSS if available, otherwise FSR | 1920×1080 | headphones |
| 4 | same highest | off | 1920×1080 | speakers |

- Run 3: the upscaler used is written in `fps_note` and in the session notes. If the menu has neither XeSS nor FSR, do not improvise run 3; record "no upscaler in menu".
- Run 4: same spot as run 2. Check whether everything heard on headphones (footsteps, Echophone signal, machines) is still audible on speakers.

## Oracles

- **Frame rate:** numbers are recorded as measured, with the method; no estimated values.
- **Audio (run 4):** a missing audio layer is a `performance` ticket only if it is the Windows system output that loses it, not "less bass on speakers". Set `audio_out` = `speakers` on that ticket.

## Out of scope

- Store-page spec figures as expected values.
- VRAM size from WMI (the field is wrong on cards above 4 GB).
- Other overlays or measurement tools.

## Evidence and reporting

- One `pmcap-*.csv` per run; `fps_note` (one line per run) and `hitch_note`; F12 screenshots for hitches.
- `Player.log` collected after the runs. `fps_note` figures are copied into the report as written.
- `coverage`: `performance` → `done` or `bug`.
- Tickets per `../schema/bug.example.json`, with `preset`, `resolution`, `dlss` and `audio_out` matching the run.
