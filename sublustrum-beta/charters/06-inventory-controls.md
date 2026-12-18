**English** · [Русский](ru/06-inventory-controls.md)

# 06 — Inventory and controls

**Mission:** Explore the spiral inventory and key rebinding with repeated open/close cycles, take/drop cycles and a rebind–restore–restart sequence to discover lost or duplicated items, UI leftovers, and bindings that do not apply or do not persist.

| | |
|---|---|
| **Timebox** | 45 min |
| **Coverage aspects** | `inventory`, `controls` |
| **Related studio fixes** | [00](00-regressions.md) items 4 (spiral inventory) and 5 (control options) |

## Setup

- Language RU, preset High, DLSS off, 1920×1080, headphones; build ID recorded.
- Capture running: frame timing, video with system audio, game log, save snapshots; F12 marks a suspected bug.
- Session opened with `Start-Session.ps1 -Charter 06-inventory-controls`.

## Areas and heuristics

### Spiral inventory

1. Open and close the inventory ten times in a row in the same spot. Watch for an item lost, an item duplicated, the grid remaining over the frame after closing.
2. Take an item, put it down, take it again. Rotate the spiral to the end in both directions, if it rotates.
3. Screenshot the grid at the moment something diverges. Without a divergence a screenshot is optional.

### Controls

4. Open the control settings and copy the actual menu item names into `notes`. Do not translate them into what they "should" be.
5. Rebind one movement key and one interaction key to free keys the game accepts. Return to the game and check both. Restore defaults and check that the defaults actually apply in game, not only on the settings screen.
6. If the game refuses a rebind, record which keys were refused.
7. Quit the game fully (not Alt+Tab) and relaunch. A rebind that was not reverted must still be in place.

## Oracles

- **Inventory:** the end of the spiral must stop, not wrap onto an empty slot so that an item exists in the world but not in the grid.
- **Inventory:** lost or duplicated items, or the grid left on screen after closing — ticket, aspect `inventory`.
- **Controls:** a refused rebind is a candidate with `regression_of` = `00 control options` only if the setting exists but the in-game action stays on the old key.
- **Controls:** a rebind lost after a full restart — ticket, aspect `controls`.
- **Controls:** defaults shown on the settings screen but not applied in game — ticket, aspect `controls`.

## Out of scope

- Save/load in general (charter 08). The restart persistence check (step 7) is the overlap with 08 and is done here; record in `notes` that it was checked within 06 rather than opening a separate session.

## Evidence and reporting

- `notes`: menu item names as shown; refused keys; restart persistence result.
- Screenshots of the grid at divergence.
- `coverage`: `inventory` and `controls` → `done` or `bug`.
- Tickets per `../schema/bug.example.json`, with `regression_of` for items 4 and 5 where applicable.
