**English** · [Русский](ru/10-stability.md)

# 10 — Crashes and logs

**Mission:** Explore the redacted logs of completed sessions, plus an optional short replay of a known route, to discover exceptions, crashes and hangs on exit.

| | |
|---|---|
| **Timebox** | Log review of completed sessions; optional replay 20 min |
| **Coverage aspects** | `stability` |
| **Related studio fixes** | — |

Replaying the chapter is not required.

## Setup

- If the game crashed on its own, this charter starts from that session: do not open a new session folder until the log of the crashed one is collected.
- For the replay: language RU, preset High, DLSS off, 1920×1080, headphones; build ID recorded. Capture running: frame timing, video with system audio, game log, save snapshots; F12 marks a suspected bug. Session opened with `Start-Session.ps1 -Charter 10-stability`.

## Areas and heuristics

1. **Log review.** For each collected session open `logs/redacted`, not `logs/raw`. Search for `Exception`, `Crash`, `Fatal`.
2. **Replay (20 min, no new puzzle).** Walk the already opened rooms of the house, open the inventory, save, load, switch the language to English and back (unless charter 07 has already shown it broken). The aim is to provoke an exception on a known route, not to find new content.
3. **Exit.** Quit through the game's own exit. If the process is still running more than a minute after exit, kill it, file a separate `stability` ticket "process hangs after exit", then run `Collect-Session` immediately.
4. **Crash mid-game.** Do not relaunch the game before `Collect-Session`: `Player-prev.log` may be the only copy, and the next launch overwrites it. Collection takes both `Player.log` and `Player-prev.log` if they changed within the session window.

## Oracles

- An exception line in the redacted log is evidence; severity is not set until the stack has been analysed.
- No matching lines: record in that session's `notes` which statement is true — "did not search the redacted logs of previous sessions for exceptions" or "searched, found none". Do not write "no crashes" based on the screen alone.
- A process that stays alive for more than a minute after exit is a `stability` ticket.

## Out of scope

- New content and puzzles.
- Submitting anything to the studio's crash channel. Unity Cloud Diagnostics may report crashes to the studio on its own; the files here are a local copy, and nothing from this toolkit is sent to the studio's form.

## Evidence and reporting

- `evidence`: name of the redacted log file; do not paste the whole stack into the ticket.
- `notes` per session: log search statement as above.
- `coverage`: `stability` → `done` or `bug`.
- Tickets per `../schema/bug.example.json`.
