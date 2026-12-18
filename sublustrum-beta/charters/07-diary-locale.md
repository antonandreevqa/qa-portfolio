**English** · [Русский](ru/07-diary-locale.md)

# 07 — Diary and localization (RU, then EN)

**Mission:** Explore diary text and voice-over in Russian and then English, switching language on the same save, to discover voice-over cut-offs, stale page hints, subtitle–voice mismatches, truncated strings and mixed-language UI.

| | |
|---|---|
| **Timebox** | 60 min, one session; do not split — the language switch on the same save is part of the test |
| **Coverage aspects** | `diary`, `localization` |
| **Related studio fixes** | [00](00-regressions.md) items 6 (EN voice-over cut-off) and 7 (last-page hint) |

Only the two languages with full voice-over on Steam (Russian, English) are tested in this beta.

## Setup

- Language RU, preset High, DLSS off, 1920×1080, headphones; build ID recorded.
- Capture running: frame timing, video with system audio, game log, save snapshots; F12 marks a suspected bug.
- Session opened with `Start-Session.ps1 -Charter 07-diary-locale`.
- Record the language exactly as the in-game menu labels it in `session.json`, not an abbreviation.

## Areas and heuristics

### Russian pass

1. Open every diary entry reached without a guide. Listen to the voice-over until silence.
2. Page through each entry to the last page.
3. Compare subtitles with what is spoken. Check UI strings for words running past the edge.
4. Item names in the inventory: screenshot the grid.

### Switch and English pass

5. Save. Switch the language to English. Load the same save. Repeat steps 1–4 on the same entries. Do not start a new game for English if the save loads: the test needs the switch in the same place.
6. Check whether any part of the UI stayed in Russian after the switch.

## Oracles

- **Voice-over cut off mid-word** — ticket, aspect `diary`. In English this is also a regression: `regression_of` = `00 EN voice-over cut-off`.
- **"Turn the page" hint on the last page** with nowhere to turn — regression of item 7, aspect `diary`, `regression_of` = `00 last-page hint`.
- **Subtitle–voice mismatch:** different meaning, or a phrase spoken that is not in the subtitle — ticket, aspect `localization`.
- **A single truncated UI string** (word past the edge) — ticket, aspect `localization`.
- **Mixed languages after the switch** — one `localization` ticket, not several; list the affected screens in `steps`.
- **Item names:** empty string, `??`, or a string in a third language — ticket, aspect `localization`.
- **Not a ticket:** wording that could be "nicer". Only truncation, empty strings, voice–text desync and mixed languages after switching.

## Out of scope

- Languages other than RU and EN.
- Stylistic edits to the translation.

## Evidence and reporting

- Screenshots of the inventory grid in each language; screenshots of truncated strings and mixed-language screens.
- **Log collection is required:** a voice clip may end early in the data rather than only "sound" cut off.
- `coverage`: `diary` and `localization` → `done` or `bug`.
- Tickets per `../schema/bug.example.json`; `language` set to the language active when the issue occurred.
