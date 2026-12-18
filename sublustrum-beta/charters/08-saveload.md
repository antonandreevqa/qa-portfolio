**English** · [Русский](ru/08-saveload.md)

# 08 — Save and load

**Mission:** Explore saving, loading, quitting and continuing through a fixed matrix of save/exit paths to discover state that is not restored, state leaking between saves, and saves that cannot be loaded.

| | |
|---|---|
| **Timebox** | 45 min |
| **Coverage aspects** | `saveload` |
| **Related studio fixes** | — |

This is a matrix: run every step, do not reduce it to "saved and loaded once".

## Setup

- Language RU, preset High, DLSS off, 1920×1080, headphones; build ID recorded.
- Capture running: frame timing, video with system audio, game log, save snapshots; F12 marks a suspected bug.
- Session opened with `Start-Session.ps1 -Charter 08-saveload`.
- One variable per session: if the language was already switched on a save in charter 07, do not change the language here.

## Areas and heuristics

After each step, one line in `notes`: step, expected, actual. Open a ticket only on a mismatch.

| # | Path | Check |
|---|---|---|
| 1 | New save inside the house (not from the pause menu mid-animation). Note the room and one item in hand or in inventory | Reference screenshot |
| 2 | Load that save from the menu without leaving the game | Room, item, time of day / lighting (if part of the frame) match |
| 3 | Exit to main menu, load the same save | Same as reference |
| 4 | Quit through the game's own exit, relaunch from Steam, Continue | Same as reference |
| 5 | Kill the process from Task Manager while in the pause menu (not during a save), relaunch | Whether the game offers to continue, and whether the frame matches |
| 6 | Second save in another room. Load the first, then the second | No item carried over from the other save |

Do not kill the process while a save is being written: it corrupts the file and makes it impossible to tell whether the game or the interrupted write is at fault.

## Oracles

- **Bug:** a different frame from the reference; an item from another save; a save that was just created cannot be loaded; Continue lands in the wrong room.
- **Not a ticket:** "loads slowly" without a wall-clock number — `notes`. Wall-clock seconds may be given in `actual`.

## Out of scope

- Language switching on a save (charter 07).
- Key binding persistence across restart (checked in charter 06).

## Evidence and reporting

- Reference screenshot and per-step screenshots; save snapshots from capture.
- **Log collection is mandatory:** a corrupted save often shows up as an exception while the screen only shows a black frame.
- `coverage`: `saveload` → `done` or `bug`.
- Tickets per `../schema/bug.example.json`; `steps` reference the matrix row.
