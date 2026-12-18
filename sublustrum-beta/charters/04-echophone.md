**English** · [Русский](ru/04-echophone.md)

# 04 — Echophone

**Mission:** Explore the Echophone detection signal with headphones, from varying distances and approach directions, to discover whether the signal reliably corresponds to findable objects.

| | |
|---|---|
| **Timebox** | 45 min |
| **Coverage aspects** | `echophone` |
| **Related studio fixes** | [00](00-regressions.md) item 2 — Echophone signal |

The studio widened the detection zone, made the signal more noticeable, and still plans to make the "object found" signal clearer. A quiet but truthful signal is their open item. A signal that is wrong is a ticket.

## Setup

- Language RU, preset High, DLSS off, 1920×1080, headphones; build ID recorded.
- Capture running: frame timing, video with system audio, game log, save snapshots; F12 marks a suspected bug.
- Session opened with `Start-Session.ps1 -Charter 04-echophone`.
- Headphones only. Do not switch to speakers in this session; headphones vs speakers is compared in charter 09.

## Areas and heuristics

1. Play until the Echophone is first in hand. One line in `notes` on how it was reached, without solving puzzles on the way.
2. **Sweep.** Walk slowly through a room where the device should already pick something up. For each detection record: what is heard, what the device shows, whether it matches an object that can be picked up. Screenshot at peak signal.
3. **Falloff.** Move as far away as possible without leaving the room. Record whether the signal drops sharply or fades out (observation).
4. **False positive.** Stand right next to an object that cannot be picked up and does not look like a target.
5. **Repeatability.** Approach the same object a second time, from the door and from the far wall.

## Oracles

- **Candidate:** a stable signal on an object that cannot be picked up and is not a target. A single click is not.
- **Candidate:** a different stable signal on the same object with the same settings on repeated approaches. `regression_of` = `00 Echophone signal`.
- **Not a ticket:** a quiet signal (studio's open item); falloff shape (observation).
- Phrase `expected` as device behaviour ("a second approach gives the same signal"), not as "it should be easy".

## Out of scope

- Puzzle solutions.
- Speaker output (charter 09).

## Evidence and reporting

- Per detection: heard / shown / matched object; screenshot at peak.
- `notes`: falloff observation; how the Echophone was reached.
- `coverage`: `echophone` → `done` or `bug`.
- Tickets per `../schema/bug.example.json` (the example ticket there is an Echophone repeatability case).
