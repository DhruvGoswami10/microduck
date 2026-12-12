# Our Duck Studio

<!-- written 2026-12-08 per Dhruv ("our version", "finish it end to end"). Replace whole when it changes. -->

Our version of the designer's **Microduck Studio** (fanhao375/microduck-replica, `software/studio`, Apache-2.0;
3D duck mesh CC BY-NC-SA 4.0, see LICENSE and web/model/NOTICE.md). Base: Studio **2026.12.3**, source revision
`9b4accc967e1d7b90bee81684221356a2c105801`, the exact version on his card's image. Our version: see
`studio/ours/routes.py` `OURS_VERSION`.

Every function of the designer's Studio is here and runs his own code: servo calibration and zero positions,
the IMU wizard, the setup checklist, warnings, the controller (gamepad, on-screen pad, keyboard WASD/QE),
camera, ToF, microphone and voice, motions, models, logs and diagnostics, Wi-Fi and hotspot, SSH access,
battery, tuning, companion-driver updates, the live 3D duck, the phone page (`/m`). His safety rules (go limp,
bus hand-over, update locks) are untouched.

## What is ours

| What | Where | Owns / triggered by |
|---|---|---|
| English everywhere (measured: all 7,433 strings in Studio's code translate; on the live pages one split-off character was left, shown in the original) | `web/ours/i18n.js` + `web/ours/en.json` (built by `ours-tools/build_dict.py` from `ours-tools/i18n-out/` + `overrides.json`) | `web/ours/boot.js`, imported first by `web/app.js` and `web/m/app.js`. Translates text at display time (Preact `options.vnode`, a MutationObserver for text his code writes directly, `confirm`/`alert`). His code and tests stay Chinese. "Chinese text" in the side bar switches it off. |
| Our look: dark by default, light switch | `web/ours/theme.js` (colour rewriting of his stylesheets, injected CSS, inline styles, SVG) + `web/ours/ours.css` (our tokens, side bar icons, his photos) | `boot.js` calls `installTheme()` before anything renders. "Light mode" in the side bar = his colours with our brand. |
| His photos | `web/ours/photos/` (frames from his 7 Dec floor videos and build photos) | `ours.css` (brand, login, home card, camera and ToF pages) |
| Home card (his photo, status, heat note, setup progress, level check) | `OursHome` in `web/ours/extras.js` | rendered at the top of the overview (`web/app.js`) |
| Level check (is it the IMU or the legs?) | `studio/ours/level.py`, `studio/ours/routes.py` (`/api/ours/level*`), `OursLevelCard` | IMU page. Only measures. A stand counts only after a lift (tilt ≥ 15° or spin) since the last one; 3 counted stands must agree within 0.7°. Writing the corrected mount is not done from our page (Studio's step 3 rewrites the whole calibration file and restarts robotd): we do it together, with the duck held. |
| Open on phone (QR codes) | `/api/ours/qr.svg` (`deps/segno`), `OursNavExtras` | side bar |
| Demo banner | `--ours-demo` flag, `/api/ours/info`, `OursBanner` | only when started with `--ours-demo` (the computer demo) |
| Computer demo with his real walk | `ours-demo/his-duck-7dec.jsonl` (from `ours-tools/make_his_fixture.py`), `ours-tools/demo_on_mac.sh` | the designer's `dev/fake_robotd.py` replays it |
| AI tools (MCP) | `ours-mcp/duck_mcp.py`, `ours-mcp/studio_client.py` | runs on the computer; a headless Studio page. Read-only plus go-limp; no driving. |
| Studio updates that would swap the app are refused | `studio/updates.py` `OURS_BLOCKED_OPS` | only when running from `/opt/our-duck/` (installed on the duck) |
| English pose names | `web/servo.js` `ALIASES` ("stand", "tuck") | servo page tool bar |
| Mac demo update guard | `studio/__main__.py` (`--dev-duck-root` also feeds the update guard) | computer only |
| Install on his current card / uninstall | `../install/install_on_duck.sh`, `uninstall_from_duck.sh`, tested by `../install/test_install.sh` | one systemd drop-in on `microduck-studio.service` (same unit, port, user, state, launcher line; our folder) |
| Our card image | `../image/build_our_image.sh` | the designer's image + the same drop-in, built without root |

Edits inside the designer's files are marked `ours 2026-12-08 per Dhruv` (app.js, m/app.js, index.html, m.html,
vendor/preact-htm.module.js export, studio/app.py routes, studio/__main__.py, studio/updates.py, web/servo.js).
`tests/test_ours_routes.py` (HooksTest) fails if an upstream merge drops one of them.

## Tests

- The designer's suite, unchanged: `python3.13 -I run_tests.py`. Gate = no new failing test names vs his
  unmodified code. 8 Dec on the Spark (Linux, 3.13): his 142 environment failures, ours the same 142, none new.
  On a Mac his code fails 71 (macOS paths); ours had 2 timing flakes that pass alone. `../updater/` is his updater
  source, there only because two of his tests import it.
- Ours: `tests/test_ours_*.py` (level check vs MuJoCo, stands, routes, hooks, update block, MCP, English
  coverage of all 7,433 strings, theme guards, photos, no emoji).
- Installer: `sh ../install/test_install.sh ../dist/our-duck-studio-<ver>.tar.gz`.

## Known limits

- Voice commands are Chinese words: the duck's speech model (Vosk small-cn) only understands Chinese. The
  English page shows the words to say in pinyin.
- Text the designer builds at run time from pieces is translated by its pieces; a few lines read a little stiff.
  When pieces don't all resolve, the original Chinese is shown instead of a guess.
- Messages robotd itself sends (its own Chinese) are translated where we know them (the startup steps); others
  may appear in Chinese.
- The demo's battery, servo and calibration panels are the designer's recorded sample; joints and IMU are his duck's.
