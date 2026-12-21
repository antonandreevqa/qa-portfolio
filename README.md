**English** · [Русский](README.ru.md)

# Anton Andreev — QA portfolio

QA engineer, eight years in QA; AI-driven QA orchestration. Hardware enthusiast with huge gaming experience. Recent games work: UFL on Unreal Engine 5.4 and 5.6, PC and consoles.

**Site: https://antonandreevqa.github.io/qa-portfolio/** (who I am and the main finding of each project on one page).

## Contents

| Project | Read | What it shows |
|---|---|---|
| Sublustrum beta test: results | [English](https://antonandreevqa.github.io/qa-portfolio/sublustrum-beta/results/) · [Русский](https://antonandreevqa.github.io/qa-portfolio/sublustrum-beta/results/ru/) | Beta test of the public playtest of Sublustrum, chapter 1 (Unity 6 HDRP), on Windows (Intel Arc A750, GTX Titan X) and Linux/Proton (Radeon 890M): 7 tickets with steps and evidence (clips, logs, saves for reproduction), 6 observations that still need a repeat, a camera-turn stutter narrowed down to Intel Arc + D3D11 by comparing three GPUs, 26 one-minute automated measurement runs on Linux, 9 design suggestions. |
| Sublustrum beta toolkit | [English](sublustrum-beta/) · [Русский](sublustrum-beta/README.ru.md) | How the testing was set up: exploratory charters, session capture on one time axis (video, every frame, CPU threads, sensors, log, saves), voice notes on a hotkey, a clip and repro package for every mark, A/B benchmark on a save with ETW stack analysis, unattended build smoke test with a PASS/WARN/FAIL verdict, unit tests and CI. |
| Rogue Trader bug report | [English](https://antonandreevqa.github.io/qa-portfolio/rogue-trader/en/) · [Русский (original)](https://antonandreevqa.github.io/qa-portfolio/rogue-trader/) | Bugs found in Warhammer 40,000: Rogue Trader (Steam 1.3.2.13), with severity, steps, saves and videos. |
| Heroes of Might and Magic: Olden Era beta test: results | [English](https://antonandreevqa.github.io/qa-portfolio/olden-era-beta/results/en/) · [Русский](https://antonandreevqa.github.io/qa-portfolio/olden-era-beta/results/) | Beta 0.82.15 (Unity 6, Steam) on Linux/Proton: Framework Laptop 16, Ryzen AI 9 HX 370 with Radeon 890M, CachyOS. Same setup as Sublustrum. A campaign blocker traced through the save files (new item ids collide with carried-over artifacts in missions 2 and 3, saves load in a loop), 10 tickets with clips, saves and logs, 3 suggestions. Testing continues. |
| Heroes of Might and Magic: Olden Era beta test: pack 2 | in progress | Observations and minor bugs that I am re-checking before publishing. |

Every page has a Russian and an English version. English versions use the names from the games' official English localisation; in the Rogue Trader report, which I played in Russian, a few labels I could not check carry the Russian original next to them.

## Contact

anton.andreev.qa@gmail.com · [LinkedIn](https://www.linkedin.com/in/akrapoy/)
