**English** · [Русский](ru/02-movement.md)

# 02 — Movement and camera

**Mission:** Explore walking pace, collision and camera in the free-roaming 3D house, with repeated passes through the same rooms and doorways, to discover whether the studio's speed change has regressed and whether movement introduces new failures.

| | |
|---|---|
| **Timebox** | 45 min |
| **Coverage aspects** | `movement`, `visual` |
| **Related studio fixes** | [00](00-regressions.md) item 1 — walking speed |

The 2008 original used fixed panoramas; the remake lets the player walk through the rooms.

## Setup

- Language RU, preset High, DLSS off, 1920×1080, headphones; build ID recorded.
- Capture running: frame timing, video with system audio, game log, save snapshots; F12 marks a suspected bug.
- Session opened with `Start-Session.ps1 -Charter 02-movement`.

## Areas and heuristics

1. **Two passes over one route.** Walk the same corridor or room twice: normal walk and with the run/sprint key held, if there is one. If there is none, record "no sprint" — a fact, not a gap in the test.
2. **On each pass check three things:**
   - collision: getting stuck, falling through the floor, camera inside a wall;
   - mouse turning stutters on the same stretch;
   - the doorway the player has to go through is readable.
3. **Camera at contrast edges.** Rotate the camera against a dark corner, a bright window and a flickering light source.
4. **Wall and doorway stress.** For five minutes walk backwards into walls and sideways through door frames.
5. **Stuck evidence.** Screenshot where the character got stuck and right after getting free. If not free, screenshot and a note that the session was interrupted by a load.

## Oracles

- **Flicker.** World flicker is part of the Flickering World look. It is a ticket only when it makes an object indistinguishable that is distinguishable in the neighbouring frame, or when UI flickers that has no reason to. If in doubt, record it in `notes` and do not raise severity.
- **Stuck.** Stuck and only a load gets the player out — bug candidate. Stuck but the player walks out — `note`.
- **Pace (fix 1).** Painfully slow walking on a clean run is a regression of item 1: `regression_of` = `00 walking speed`. Pace that is merely not to one's liking but workable is a `note`, not `major`.

## Out of scope

- A save that places the character inside a wall belongs to [08-saveload](08-saveload.md); here only record that it happened.
- Frame rate measurement (charter 09).

## Evidence and reporting

- `notes`: sprint present or not; per pass, the three checks above.
- Screenshots of stuck positions and of flicker that hides an object.
- `coverage`: `movement` and `visual` → `done` or `bug`.
- Tickets per `../schema/bug.example.json`, with `regression_of` for item 1 where it applies.
- Rolling back the session folder does not repair the game state.
