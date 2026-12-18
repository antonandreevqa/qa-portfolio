**English** · [Русский](ru/05-organophone.md)

# 05 — Organophone

**Mission:** Explore the Organophone by playing with what the machine itself presents, at a constant volume, to discover whether it keeps its own state consistent between sound, mechanism, repeated actions and leaving the room.

| | |
|---|---|
| **Timebox** | 45 min |
| **Coverage aspects** | `organophone` |
| **Related studio fixes** | — (rated the most interesting puzzle in the studio's survey) |

The goal is not to solve the puzzle but to check whether the machine holds its state.

## Setup

- Language RU, preset High, DLSS off, 1920×1080, headphones; build ID recorded.
- Capture running: frame timing, video with system audio, game log, save snapshots; F12 marks a suspected bug.
- Session opened with `Start-Session.ps1 -Charter 05-organophone`.
- The Organophone is about sound: same volume for the whole session. If playing on speakers, record the session as `speakers` and do not switch outputs mid-session.

## Areas and heuristics

1. Do not look for notes or the solution. Work with what the machine shows.
2. **Per change:** three lines in `notes` — what was done, what was heard, what was seen. Screenshot only when picture and sound disagree (a change is heard but nothing moved on the machine, or the reverse).
3. **Repeat.** Repeat the last action twice in a row, if the machine allows it.
4. **Leave and return.** Go to the neighbouring room and come back.
5. If the Organophone is not reached without a guide, set `organophone` to `blocked`. Do not follow a walkthrough to tick the box.

## Oracles

- **Bug candidate:** the repeated action gives a different result.
- **Bug:** a state the machine had shown as accepted silently rolls back after leaving the room. `actual` includes the words "after returning to the room".
- **Bug:** sound and mechanism out of sync.
- **Bug:** an exception in the log on a gesture that on screen "just did not work".
- **Not a ticket:** difficulty, aesthetics.

## Out of scope

- Puzzle solutions, notes, walkthroughs.
- Other machines (charter 03).

## Evidence and reporting

- `notes`: did / heard / saw for every change.
- Screenshots of sound–picture mismatches.
- **Log collection after exit is mandatory.**
- `coverage`: `organophone` → `done`, `bug` or `blocked`.
- Tickets per `../schema/bug.example.json`.
