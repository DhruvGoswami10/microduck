# MicroDuck, our version

<!-- written 2026-12-12 per Dhruv ("push this to my personal repo… we also do a release"). Replace whole when it changes. -->

A home-built MicroDuck: a small walking duck robot (Pollen Robotics design, fanhao375's replica with Feetech
HD-1910 servos, Radxa ZERO 3W, 823 g with battery). This repo holds our own software for it, the simulator
work, the measurements of the real duck, and the proof videos.

**Status: lab snapshot, not a product.** Nothing in here has been installed on a real duck yet. Read the
board below before you try anything.

## Where each move really is (12 Dec 2026)

| Move | Stage | What that rests on |
|---|---|---|
| Forward roll, sit and stand, idle bob, crouch | Worked on the real duck | 11 Dec, designer's software, old motor driver |
| Head and beak dance | Worked on the real duck | 12 Dec, only the head moves |
| Scoot (Hannes von Essen's policy) | Works in the simulator | Not on the real duck yet |
| Headstand from standing (Zach Garner's policies) | Works in the simulator | 4 of 4 with no joint limits, 2 of 4 with the real ankle and knee limits. Never run on any real duck |
| One-leg pose (Rémi Fabre's policy) | Works in the simulator | 10 of 12. Never run on any real duck |
| Headstand placed by hand, jump (designer's) | On the duck, not proven | |
| Body dance | Not built | |

Videos: `our-duck/proof/`. Simulator clips are our simulator of this duck. "Real" clips are a replay of the
duck's own recording (joint angles, tilt, its own position estimate), not camera footage.

**Known gap:** the simulator matches the real duck standing still, but not walking. With the same key presses
the real duck keeps stepping back after a right turn and the simulator duck stops
(`our-duck/proof/side-by-side-right-turn-real-vs-simulator.mp4`).

## What is here

| Folder | What |
|---|---|
| `our-duck/studio/` | Our Duck Studio: the designer's Studio 2026.12.3 in English, our dark look, a level check, phone QR, AI tools. Tested on a computer only. What is ours: `our-duck/studio/OURS.md` |
| `our-duck/studio-129/` | Work in progress: the same, merged onto the designer's 2026.12.9. Not translated, not tested, never opened in a browser |
| `our-duck/studio-ui2/` | Work in progress: a new interface design. Not finished |
| `our-duck/install/` | Scripts to put Our Duck Studio on a duck that already runs the designer's card (keeps calibration). Dry run by default. Never run on a real duck |
| `our-duck/twin/`, `our-duck/tools-community/` | The simulator of this duck and the test scripts (headstand, one-leg, scoot, standing, proof videos) |
| `our-duck/skills-kit/` | Notes, simulations and packages for scoot, one-leg, headstand and a dance |
| `our-duck/proof/`, `our-duck/report/` | Proof videos and the project page |
| `floor-baseline/` | Recorder and analysis tools for the real duck, with the summaries of 7 and 11 Dec 2026. Raw recordings are in the release, not in git |
| `tools/get_designer_release.sh` | Fetches the designer's signed software package and checks its hash |

## Credits and licences

- Robot design and software: [Pollen Robotics microduck](https://github.com/pollen-robotics/microduck) (Apache-2.0).
- HD-1910 replica, Studio, updater, card image: [fanhao375/microduck-replica](https://github.com/fanhao375/microduck-replica).
  Studio code is Apache-2.0; the 3D duck model inside the app (`web/model/`) and his documentation are
  CC BY-NC-SA 4.0. His licence text is in each app folder (`LICENSE`, `web/model/NOTICE.md`).
- Scoot: [HannesVonEssen/microduck-backwards-scoot](https://huggingface.co/HannesVonEssen/microduck-backwards-scoot) (Apache-2.0).
- One-leg: [RemiFabre/microduck-flamingo-cycle](https://huggingface.co/RemiFabre/microduck-flamingo-cycle) (Apache-2.0).
- Headstand: [zachgarner/microduck-headstand](https://github.com/zachgarner/microduck-headstand). No licence is published, so its
  model files are **not** in this repo; `our-duck/skills-kit/yoga/sim-models/sources.json` lists where they come from.
- Emotion sounds and motions in the 2026.12.9 app folder: Pollen Robotics [microduck_emotions](https://github.com/pollen-robotics/microduck_emotions) (Apache-2.0), with the designer's `NOTICE.txt` next to them.
- The duck shown in the simulator videos and in the app's 3D view is Pollen Robotics' model (through the designer's replica).
  Those renders are shared under CC BY-NC-SA 4.0, like the model: credit them, no commercial use, same licence.
- Small Python and JavaScript libraries inside the app folders (`deps/`, `web/vendor/`) keep their own licences next to them.
- Our own code and notes: no licence chosen yet. Until one is added, please ask before reusing them.

What was left out, and why: `NOT-IN-THIS-REPO.md`.
