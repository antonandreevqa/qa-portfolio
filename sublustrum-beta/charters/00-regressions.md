**English** · [Русский](ru/00-regressions.md)

# 00 — Studio fix list → charter mapping

This is a reference page, not a session charter. `Start-Session.ps1 -Charter 00-regressions` refuses to open a session by design.

On 17 Nov 2026, after the open playtest of chapter 1, the studio published a list of changes already made. Each item below is verified inside a regular charter. A ticket that concerns one of these items sets `regression_of` to the reference in the last column. An empty `regression_of` means the issue was not on the studio's list.

| # | Studio fix | Verified in | `regression_of` |
|---|---|---|---|
| 1 | Walking speed increased; some interactions shortened | [02-movement](02-movement.md) | `00 walking speed` |
| 2 | Echophone detection zone widened; audio and visual signal made more noticeable. The studio still plans to make the "object found" signal clearer | [04-echophone](04-echophone.md) | `00 Echophone signal` |
| 3 | Machine feedback: after turning a valve or a tap, the change should be visible or audible | [03-machines](03-machines.md) | `00 machine feedback` |
| 4 | Spiral inventory cleaned up | [06-inventory-controls](06-inventory-controls.md) | `00 spiral inventory` |
| 5 | More control settings added | [06-inventory-controls](06-inventory-controls.md) | `00 control options` |
| 6 | English voice-over of one diary entry was cut off on the last sentence; reported as fixed | [07-diary-locale](07-diary-locale.md), EN pass | `00 EN voice-over cut-off` |
| 7 | "Turn the page" hint removed when the page is already the last one | [07-diary-locale](07-diary-locale.md) | `00 last-page hint` |

## Notes for testers

- **Item 2.** A signal that is merely quiet is a known open item on the studio side, not a finding. A finding is a signal that is consistently wrong: present where there is nothing, or missing on the second approach to the same object.
- **Difficulty.** In the studio's survey the Organophone was rated the most interesting puzzle and the basement cooling the one most often named the hardest. Difficulty by itself is not a bug. A bug is a machine that does not change the state it has itself shown, or a repeated action that gives a different result without a cause in the world.

## Survey figures

The studio's survey reported that the share of players rating the pace "normal" rose by 24 points after the closed test, and that about 86% rated Echophone clarity 4 or 5 out of 5. These are the studio's figures, not measurements from these sessions, and are not copied into reports as such.
