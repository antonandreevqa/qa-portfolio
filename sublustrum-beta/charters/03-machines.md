**English** · [Русский](ru/03-machines.md)

# 03 — Machines and feedback

**Mission:** Explore the valves, taps and the basement cooling machine with a fixed before / action / repeat procedure to discover whether every accepted action produces a visible or audible state change, and whether repeated actions are consistent.

| | |
|---|---|
| **Timebox** | 60 min |
| **Coverage aspects** | `machines`, `visual` |
| **Related studio fixes** | [00](00-regressions.md) item 3 — machine feedback |

The studio described its fix as: after turning a valve or a tap, the change should be visible or audible. The basement cooling was most often named the hardest puzzle in the survey; difficulty is not recorded as a bug.

## Setup

- Language RU, preset High, DLSS off, 1920×1080, headphones; build ID recorded.
- Capture running: frame timing, video with system audio, game log, save snapshots; F12 marks a suspected bug.
- Session opened with `Start-Session.ps1 -Charter 03-machines`.
- Volume stays fixed while checking one machine. If it was changed, restart the check and record the volume in `notes`.

## Areas and heuristics

For every machine reached in this session (covering the whole chapter is not required), run the same triple:

| Step | Action | Record |
|---|---|---|
| Before | — | Screenshot; one line: what is visible, what is audible |
| Action | One action: turn, press, lever | Screenshot immediately after |
| Repeat | The same action again, if the game allows returning to the state | Compare the second result with the first |

- **Basement cooling** is mandatory if it is reached without a guide. If it is not reached, set `machines` to `blocked` and record where progress stopped. Do not open a walkthrough to finish the basement.

## Oracles

- **Bug:** after the action there is neither a visual nor an audible change, although the controls consumed the action (hand animation played, cursor reacted).
- **Bug:** the same gesture repeated gives a different result while nothing in the world was changed between the gestures.
- **Not a ticket:** "I did not understand the puzzle" — `notes`.
- Regression of item 3: `regression_of` = `00 machine feedback`.

## Out of scope

- Puzzle solutions and walkthroughs.
- Organophone (charter 05).

## Evidence and reporting

- The before / action / repeat screenshots and lines for each machine.
- **Log collection is mandatory** (`Collect-Session`), even if every machine visibly responded: machines tend to raise exceptions that look like "nothing happened" on screen.
- `coverage`: `machines` and `visual` → `done`, `bug` or `blocked`.
- Tickets per `../schema/bug.example.json`; the redacted log file goes in `evidence` where an exception matches the action.
