**English** · [Русский](ru/01-cold-start.md)

# 01 — Cold start

**Mission:** Explore the first hour of chapter 1 from an empty profile, without a guide and without prior knowledge of the 2008 original, to discover whether the game makes clear what the player is expected to do.

| | |
|---|---|
| **Timebox** | 45 min; ends at the first tool or first clearly presented machine |
| **Coverage aspects** | `onboarding` |
| **Related studio fixes** | — |

Three quarters of the studio's survey respondents were new to Sublustrum, so this is the main audience for the first hour.

## Setup

- Language RU, preset High, DLSS off, 1920×1080, headphones; build ID recorded.
- Capture running: frame timing, video with system audio, game log, save snapshots; F12 marks a suspected bug.
- Session opened with `Start-Session.ps1 -Charter 01-cold-start`.
- **Empty profile.** Delete the Sublustrum saves left from a previous run, and only those. If the save location is uncertain, do not delete anything: record in `notes` that the run did not start from an empty profile and set `onboarding` to `blocked` in `coverage`.

## Areas and heuristics

1. Launch the playtest from Steam. Do not open settings until the game leads there or progress is impossible without them. "Unreadable without changing settings" is an observation for `notes`.
2. Play until inside the house and until it is clear which objects can be interacted with. Record in `notes` the wall-clock minutes to the first understood interaction (this is a time measurement, not a frame rate).
3. Every time it stays unclear for five minutes what the game expects: screenshot plus one line in `notes` — current location and what has already been tried. Do not look up a walkthrough.
4. Stop when the game first hands over a tool or clearly presents a machine. Machines, Echophone and Organophone are covered by their own charters.

## Oracles

- **Bug:** the game does not let the player progress after a clear action that the game itself highlighted.
- **Bug:** objective text is truncated so that the sentence is missing.
- **Note, not a bug:** "I did not figure it out right away" — `notes`, severity `note`, not `major`.

## Out of scope

- Puzzle solutions and walkthroughs.
- Machines, Echophone, Organophone (charters 03–05).
- Settings and controls (charter 06).

## Evidence and reporting

- `notes`: minutes to first understood interaction; each five-minute stall with location and attempts; whether the profile was empty.
- Screenshots for each stall.
- `coverage`: `onboarding` → `done`, `bug` or `blocked`.
- Tickets per `../schema/bug.example.json`: `aspect`, `title`, `severity`, `build`, `language`, `preset`, `dlss`, `resolution`, `audio_out`, `steps`, `expected`, `actual`, `evidence`, `regression_of`.
- Rollback of a session folder does not restore deleted game saves; delete saves only when the folder is certain.
