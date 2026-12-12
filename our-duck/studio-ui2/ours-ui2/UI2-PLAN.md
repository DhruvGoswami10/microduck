# Our Duck Studio — new UI (ui2)

<!-- written 2026-12-08 ~18:10 UAE per Dhruv ("here is the link for full UI ... this also includes the phone screens";
     "super carefully designed so make sure everything works"; floor only on the Servos 3D view; a more polished 3D
     duck). Replace whole when it changes. -->

**Source of truth for the look:** his Claude Design canvas "Pad redesign",
https://claude.ai/artifact/FAHFoHXERRCtrrHC3MWezL (read-only for us; we never publish to it). A copy of its 16
artboards is in `design/` (taken 8 Dec 18:00 UAE). **He is adding light mode to the same canvas:** re-read it before
building light mode, and ship dark until then. `design-outline.md` = every screen's headings, cards, buttons and data
labels (made by `tools/design_outline.py`).

**Where it is built:** this folder `studio-ui2/` is a copy of `studio/` (8 Dec 18:00 UAE). It runs on
**:8092** with its own fake robotd (`ours-ui2/demo_ui2.sh`). His :8090 demo keeps running the current version from
`studio/` and never shows half-built work. **Tonight's install on the duck uses the existing `dist/`
(2026.12.8-ours.1) and is not touched by this work.** When ui2 is complete and checked, it replaces `studio/`
whole, ships as `2026.12.8-ours.2` or later through the tested reinstall path, and this copy is deleted the same
day (one owner).

## Phases (in order)
1. Tokens and shell: side menu, top bar (status, demo pill, Auto, Safe shutdown, Go limp + Space), phone frame.
2. Overview (hero + live 3D duck **without a floor**, setup checklist, health, AI debug card); Open on phone.
3. ToF, Logs, Camera.
4. Microphone, Motion, Settings.
5. Servos (3D duck **with a floor**), IMU, Controller. The designer's components (servo take-over, calibration writes,
   IMU wizard step 3, the deadman, the pad) are mounted inside the new frames, never re-implemented.
6. Phone screens: Overview, Controller (portrait and landscape), Camera, More.
7. The polished 3D duck (his ask): render like the design's hero image (`design/duck-render.png`): white matte
   shells, dark grey servos, amber trim, teal soles, soft studio light with reflections, soft shadow. It must stay
   light enough for a phone.

Each page is checked against its artboard by screenshot, side by side, before the next one starts.

## Design -> app (what each screen binds to)
| Design screen | Today's app parts and data |
|---|---|
| Shell | `Nav`, `TabBar`, `TopBar`, `EStop` (already binds Space), `AutoToggle`, `shutdown-button.js` |
| Overview | `Overview`, `Stage` (duck3d), `Onboard` (checklist rows from state.onboarding), health from state, SSH link |
| Controller | `Band`/`pad.js` (Drive), `audio-interaction.js` (voice and music), recorder, `actions.js`, E-stop check, `tune.js`, `models.js` |
| Microphone | `microphone.js`, `settings-microphone.js` |
| Camera | `camera-link.js` (WebRTC, port 8443) |
| ToF | `sensors.js` (ToF) |
| Servos | `servo.js` (+ duck3d with floor) |
| IMU | `imu.js` + our `OursLevelCard` |
| Motion | `actions.js`, `motion-studio.js`, `models.js` |
| Logs | `LogsPage` |
| Settings | `Settings`, `wifi.js`, `settings-access.js` (HTTPS, passwords, SSH), `settings-ai.js`, `settings-updates.js`, `settings-battery.js`, `maintenance.js` |
| Open on phone | our QR (`/api/ours/qr.svg`) |

## In the app but not in the design (kept, restyled with the new tokens)
Login page, walk-models page (`/models`), SSH and software-update sections, the servo take-over bar, the E-stop
"unavailable" state, startup status, communication health, warnings, the update-blocked message, confirm dialogs,
the Chinese-text toggle, the demo banner.

## Controls to check against the backend before wiring (dead controls are shown greyed with the reason)
- Camera "Light" switch: no light hardware yet (the RGB LED is on order); greyed out until it exists.
- Checklist Done / Skip / Redo: wire to the designer's onboarding actions if they exist.
- Safe shutdown: `shutdown-button.js`.
- "Auto": `AutoToggle` (greyed with robotd's reason, as designed).

## Things that bite quietly
- Fonts: Inter and Space Grotesk get vendored as woff2 (the duck's hotspot has no internet).
- Images: the canvas's `/_blob/` pictures only exist in the artifact. The hero uses the live duck3d, and the avatar
  uses `web/ours/photos/duck-avatar.jpg`.
- `theme.js` rewrites colours at runtime. New ui2 components are excluded from it, and each old rule is deleted in
  the same change that replaces it.
- The i18n layer keeps translating reused designer parts and leaves our English alone.
- Tests: HooksTest, the English coverage test and the no-emoji test; the gate stays "no new failing names".

## Progress (replace this section whole as phases land)
- **9 Dec 10:13 UAE — rework after his review (8 Dec ~23:00: "janky", duck through the floor, 3D not moving like the
  designer's, laggy controls, unpolished).** The gate is now a rendered pair: his artboards rendered locally with the
  canvas runtime next to the app at the same size (scratch `design-render/`, served on :8777).
  - Done and checked by rendered pair: Controller (health strip, duck state with Z X C V, Drive card in his layout,
    pads in one row with their keys, Actions in his button style with key badges, Voice and music, Record and
    playback, Emergency stop, Feel tuning, Motion models); Settings › Connection (QR beside each address, WiFi table,
    certificate buttons); health tiles on the Overview; top bar reads "Connected · motion mode".
  - 3D duck: feet stay on the floor through every pose and tilt (`Duck3D._seat`, only where a floor is drawn); his
    Drive-card floor (3 cm grid, fades out inside the view, no grey box in light mode); colours and light matched
    side by side to his render (`design/duck-render.png`).
  - Keys from his design: one table `ACTION_KEYS` in pad.js drives the badges and the dispatch; they work only while
    the pads have focus (the designer's gate); holds stop on keyup / blur / leaving; arrows = Head (0.6 of full).
  - Demo: `--still-unless-moving` in dev/fake_robotd.py (opt-in, demo_ui2.sh uses it): the demo duck stands still and
    walks only while driven (it used to replay the 7 Dec walk nonstop, so it "marched" whatever was pressed).
  - Lag, measured in his Chrome with real mouse input: new 23 ms press→first command vs 12 ms original; release→stop
    ~1 ms both; 120 fps both. The 3D costs ~0.2 ms a frame and redraws only when the duck moves.
  - New mechanisms: ACTION_KEYS + keyCap (pad.js); useHold (pad.js, the hold buttons and hold keys share it);
    Duck3D `_seat`/`_soleMin` and the 'drive' view; RunDetails (tune.js, folded on the Controller); CARDS exported
    from ours/ui2/phone.js (Settings addresses use them); --still-unless-moving (fake robotd).
  - Moved: the gamepad e-stop test into the folded Gamepad card; the run-status card into folded "Run details".
  - Tests added: feet on floor (duck3d_unit.mjs), DemoDuckTest, ControllerKeysTest, FramesTest, PhoneControllerTest.
  - Still to match: IMU (status card rows, mount-orientation card), Motion (his keys are keyboard keys; the app
    binds gamepad buttons — ask him), Microphone device icons, Overview hero spacing, phone pass after today's changes.
- 8 Dec 23:17 UAE: correction — the 22:40 "all built and checked" was wrong (markup, not rendered pairs).
- Snapshots: `20 Our Duck/studio-ui2-snapshots/` (18:26 and 23:17 on 8 Dec).
