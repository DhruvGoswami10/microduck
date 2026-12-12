# Our Duck

<!-- written 2026-12-08 per Dhruv; replaced whole 11:30 UAE the same day (Our Duck Studio replaces duckhub; card image built).
     Replace whole when it changes. History of the night: RUNLOG.md -->

Everything for our own version of his MicroDuck: our app (Our Duck Studio), our card image, the twin that
reproduces his duck's walk problems, and the training that tried to fix them.

| Folder / file | What | How to use |
|---|---|---|
| `studio/` | **Our Duck Studio**: the designer's Studio 2026.12.3 with every function, in English, our dark design, his photos, Level check, phone QR, AI tools. What's ours: `studio/OURS.md` | demo on the Mac: `sh studio/ours-tools/demo_on_mac.sh` -> http://localhost:8090 |
| `studio/ours-mcp/` | AI tools (MCP): a headless Studio page; read-only + go limp | `claude mcp add duck -- python3 ".../studio/ours-mcp/duck_mcp.py" --studio http://duck-7c42.local:8000` |
| `install/` | Put Our Duck Studio on his CURRENT card (keeps calibration, robotd, Wi-Fi; backup first) + uninstaller + test | `scp dist/* radxa@duck-7c42.local:/tmp/` then on the duck `sudo sh /tmp/install_on_duck.sh /tmp/our-duck-studio-<ver>.tar.gz` (dry run), add `--apply` |
| `dist/` | The bundle for the duck (+ sha256) and the two install scripts | made by `sh studio/ours-tools/make_bundle.sh` |
| `updater/` | The designer's updater source, only because two of his Studio tests import it | not shipped |
| `image/` | Our card image: the designer's image + Our Duck Studio, built without root (`build_our_image.sh`) | a FRESH card: factory calibration and first-boot, like the designer's image. Not for his current card. |
| `twin/` | His duck in simulation, driven by the real duck software (robotd 0.15.1); judge scripts | on the Spark, see RUNLOG.md |
| `training/` | His walk -> trainable checkpoint, bundling | see RUNLOG.md |
| `report/` | The overnight report (walk problems, twin, training) | artifact link in RUNLOG.md |

Last night's `app/` (duckhub) is retired: moved to the Trash on 8 Dec (`~/.Trash/our-duck-app-duckhub-retired-20261208`),
its Spark copy and hubs stopped. Its Level check moved into Our Duck Studio; its Wi-Fi, camera, walk-swap,
controller and web page are replaced by the designer's own (in English) inside Our Duck Studio.

## Rules this code keeps

- One owner per job: Our Duck Studio runs INSTEAD of the designer's Studio (same service), never next to it.
  It talks only to the duck's own daemons (robotd, configd, mediad, tofd) through the designer's code paths.
- The designer's safety code (go limp, servo bus hand-over, update locks, IMU wizard) is his, unchanged.
- Calibration is only written by robotd through Studio's own flows; our Level check only measures (writing a
  corrected mount is done together, with the duck held).
- AI agents can watch and make the duck go limp; they cannot drive it.
- Every injected twin factor (COM shift, IMU tilt, joint offset) is labelled as injected.
