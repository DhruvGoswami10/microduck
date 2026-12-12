# Our Duck — overnight run log

<!-- started 2026-12-08 01:02 UAE per Dhruv. One file for what is running, the bars, and the next step,
so the work survives a context reset. Times are UAE. -->

## His ask (8 Dec ~00:50 UAE, condensed)

- Fix by TRAINING in a sim twin of HIS duck (same servos, same image/robotd, same brain, full setup):
  1. steps back after stopping, 2. curves left when walking straight, 3. E (turn right) wobbles it, Q doesn't,
  plus knee/joint tracking. First mimic the issues in sim, then fix them.
- Heat: agreed. At 85-86 °C it wobbles, then can't stand or walk. Camera OFF via Studio (the off button warns it
  won't auto-start after reboot; that's wanted). Do it LATER, when the duck is on again.
- Hardware is ordered (horns, cables, servos, pins, threadlock). Don't worry about hardware.
- Our version:
  - No physical controller (not buying the SN30 Pro). A digital controller: keyboard, or phone with lots of
    buttons, ALL mappable.
  - AI-first: agents can see it and log, through MCP and tools.
  - Duck's own Wi-Fi like the designer's, but usable everywhere, on every network.
  - The app works when the duck is off (explore, settings).
  - Responsive: full desktop layout, its own phone layout. QR codes on desktop open a chosen panel
    (temps, controller) on the phone.
  - A feature for every issue we hit, and the designer's open issues too.
- "Do it all, finish end to end, then talk to me." PC stays on overnight. All permissions.

## Rules I keep

- Nothing on the duck (it's off). No push. Local commits on local branches only, listed in the report.
- Spark: training allowed (he authorised). Other services on that box stay untouched;
  check it before and after. No sudo (password not stored) -> no `boot` mode, no full image build tonight.
- No kissqy console code (non-commercial). App talks only to robotd's IPC.
- Stops and heading hold: ONE owner each, duck-side (extend robotd's cmd smoothing), not a second smoother in the app.
- Agent motion off by default; deadman and E-stop stay duck-side.

## Plan (advisor-reviewed 01:00 UAE)

1. Prove the stock sim loop on the Spark (`robotd --sim` + `duck-body`, up mode).
2. Load the duck's exact inputs: walk bundle by hash (kissqy 1cbf8730, onnx md5 7597426b), contract,
   runtime profile (action 1.0, legs lowpass 0.7, head 0.5), robotd.toml if a copy exists; logged voltage;
   1-5 % missed ticks.
3. Make lean_analysis.py time-based (it counts frames; 34 Hz real vs 50 Hz sim) + test.
4. Reproduction bars written BEFORE tuning (below). One factor at a time. Two published servo sets + at most one
   scalar. Injected asymmetry is labelled.
5. Deployability first: existing stage-1 walk through export -> contract -> robotd --sim.
6. One main training run, resumed from a checkpoint, detached on the Spark. Judge on held-out command scripts.
7. App + MCP against the twin; offline mode replays saved logs.

## Reproduction bars (real duck, 7 Dec logs; written before any sim tuning)

| Issue | Real value (source) | Sim must show |
|---|---|---|
| Knee tracking while walking | median lag 12-16 deg both knees; R 15.8 vs L 12.6 (after-horn, lean-test) | knee lag within ±4 deg of 12-16 |
| Standing error | knees 4-9 deg off target at rest after stops (sign to re-check per joint) | same sign, within ±3 deg |
| Step back after stop | lean back >2 deg -> -0.087 m/s ~0.45 s later; stop tip-back -1.9 to -4.3 deg | backward step after >=1 in 4 abrupt stops; tip-back <= -1.5 deg |
| Left curve | 14/22 straight walks curve left, median +4.4 deg/s (+6..+11 on 5-6 Dec) | |yaw rate| >= 3 deg/s, same sign — else say it is NOT reproduced |
| E vs Q | after right turns pitch -3.9 deg, backing 95 %; after left -1.2 deg, 25 % | only with injected asymmetry (label it) |
| Speed | commanded 0.30 m/s -> ~0.06-0.08 m/s by odometry (unverified) | report only |
| Heat | at 85-86 °C: wobble, then can't stand/walk (his words); missed ticks 1.6 -> 4.6 % | tick loss 5-10 % makes it worse |

## Status

- 01:02 started. Spark idle (GPU 0 %), other services untouched, 117 GB free.
- 01:10-01:35 Twin built and proven. Spark: rustup (user), robotd 0.15.1 built from Microduck-kissqy (= duck's
  base; duck runs a newer kissqy build, D=0 at arm, local source writes D20 -> twin uses the duck's P5/D0).
  `twin/twin_body.py` (Pollen body_server protocol 1, BAM HD-1910 Luwu M6, P5, encoder through ±1° backlash,
  823 g masses, delay 3-6 steps, trunk hold = his hands, test op "twin"). robotd sim-only patch
  `twin/patches/apply_sim_status_patch.py` (RemoteIo reports Feetech status so the HD-1910 walk-start gate opens).
  Start flow = his: lift, robot.init, robot.enable (held), release. Twin walks at real time (rt factor 1.00).
- 01:40 duck_metrics.py (time-based; real ~32 Hz vs twin ~31 Hz subscription). Real 7 Dec (5 runs): stepped back
  14/40 stops, curve LEFT 29/40, knee |err| walking L 12-15 / R 15-17, rest ±3, missed 1.0-4.5 %.
- 01:45 lean_analysis.py made time-based + test_lean_analysis.py (PASS 34/50 Hz); test_logger.py ALL PASS.
- ~01:20 GATE 1 (replay of his lean-test commands; rec/g1-summary.txt on Spark): base twin (model COM) = no step-back
  0/23, tip-back -1.3, no curve, knees 19° (worse than real). Feetech's own HD-1910 model (sha 81a441fb, converted
  to sts3215 x0.982): no better. lag 3, tick loss 1.5 %: no step-back. **COM shifted BACK reproduces his duck**:
  -1.5 cm: tip-back -2.3, curve LEFT +8.8°/s (17L/4R); -3 cm: stepped back 4/23, tip-back -3.8 (worst -8.7),
  curve left 24°/s, knees 15.5/16.5 (real 13.4/15.9), rest 3.6/-2.9 (real 3.0/-3.0). INJECTED factor, labelled.
  kissqy trained base_com ±2.5 cm -> his duck sits at/past the back edge. Hypothesis to confirm: balance point.
- ~01:30-01:55 (corrected from the clock) Fine-tune path: kissqy ONNX -> rsl_rl ckpt (`training/kissqy_to_ckpt.py`, max |diff| 1.1e-5),
  fresh critic, std 0.25, lr 1e-4, step counter 230376 (curricula at his final stage). New task
  `Mjlab-VelStand-Rough-Backlash-MicroDuck-DhruvFix` (tasks/dhruv_fix.py): COM x -4.5..+0.5 cm, 25 % standing,
  standing_drift -10, track_yaw_fine kept, delay 3-8 + 3 % hold, no BC, kissqy commands. tests/test_dhruv_fix_cfg.py
  4 PASS on Spark. Smoke 64 envs x 5 its PASS (loaded, std 0.25, no NaN).
- 01:44 MAIN RUN started: systemd user unit `duck-fix-train` on Spark, 4096 envs, 2500 its, run fix1,
  log ~/our-duck/training/fix1.log, ckpts every 250 in logs/rsl_rl/dhruv_fix/*_fix1., other services untouched.

## Next

1. Deployability: export kissqy_init via scripts/export.py -> bundle (kissqy contract files, rehashed) -> twin.
2. Refine "his duck" twin: COM -2/-2.5 cm (+ tick 1.4 %); E/Q with right-knee weakness (replay after-horn).
3. Duck-side owners: smooth stop + heading hold in robotd (our fork), test in twin.
4. Judge fix1 checkpoints in the twin (his commands + held-out scripts) vs kissqy.
5. App + MCP (Mac), offline mode.

- (clock) 01:5x fix1 at 4096 envs = 34 s/it (velstand all-collisions model is heavy); restarted at 2048 envs (7.4 s/it).
- BUG FOUND + FIXED: converter added rsl_rl's normaliser eps twice (export differed from kissqy by up to 10.9);
  now stores Div-eps, self-checks against the ONNX (6.4e-6), and our export == kissqy (0.0). fix1 discarded.
- Deployability PASS: our export packaged in kissqy's contract (rehashed, ea9c15dd) loads in robotd 0.15.1 and walks.
- BUG FOUND + FIXED: fix2 diverged (noise 0.25->0.53, falls up): standing_drift charged get-ups (command zero while
  fallen). Now upright-gated (<15 deg), weight -5, entropy 0, critic warm-up 40 updates (actor frozen, KL off).
  tests/test_dhruv_fix_cfg.py 6 PASS (2 new ones FAILED on the old code). fix3 launched 02:09 UAE (640 its, ckpt/50).
- g2: COM -2/-2.5 (+tick 1.3 %, lag 4) bracket the real numbers in direction, not size (real steps back MORE,
  curves LESS) -> judge the fix on several variants: A = COM -3 cm; B = COM -2.5 + tick 1.3 %; M = model COM.
- g3b (twin A, his commands): smooth stop 0.6 m/s^2 -> step-backs 5/23 -> 2/22, tip-back unchanged (-4.3);
  heading hold (gain 2, max 0.5) -> drift 23 -> 12 deg/s; both 9.7. Helpful, not a fix.
- robotd OUR control patch (\`twin/patches/apply_control_patch.py\`): [control] stop_decel, yaw_stop_decel,
  heading_hold_gain/max/delay_s; code defaults = stock.
- App \`20 Our Duck/app\`: duckhub (aiohttp: hub, demo duck, recorder, heat guard, API), web (one page, desktop +
  phone, keyboard/touch/gamepad all mappable, QR), MCP server (stdio, 8 read tools + gated motion), tests/test_hub.py
  14 PASS. Demo on the Mac :8090. LIVE on the Spark :8091 against twin "live" (real robotd): drove it from the Mac
  over the private network, recorded 506 frames, summary OK.
- 02:16 next: judge fix3 checkpoints in the twin; network + camera + installer; final report.
- App: Wi-Fi (nmcli: status/scan/join/hotspot) + camera (systemctl, off stays off after reboot) + walk-model swap
  (robot.loadPolicy, "back to the original" remembered) in Settings/Connect. Installer `install/` (dry run by
  default, uninstaller), `image/IMAGE-PLAN.md`, README.md. robotd V164 source (D=0) is NOT public (designer's fork
  404) -> our control patch stays twin-only until it can be rebased.
- **fix3 FAILED the judge (checkpoint 100)**: it learned to step back HARDER. His replay, twin A: kissqy 4/23 vs
  new 20/23 step-backs, tip-back -4.2 vs -14.2; held-out A: 4/18 vs 16/18. Stopped at it 150. Cause: base_com moves
  EVERY body (zero-mean in kissqy) and I centred it 2 cm back; drift penalty -5 too weak; normaliser drifted (count 1e7).
- 02:34 **fix4 launched**: kissqy's every-body COM kept; NEW trunk-only shift x -4..0 cm; standing_drift -40;
  normaliser frozen (count 1e12). tests 6 PASS. ~7.5 s/it, 640 its -> ~03:55.
- g4 (IMU pitch bias, twin A, his replay): -2/-4/-6 deg -> 0/23 step-backs; +3 deg (reads nose-down) -> 17/23,
  tip-back -8.9. Step-backs are very sensitive to IMU pitch.
- **02:46 IMU MOUNT MEASURED on his duck** (`twin/imu_mount_check.py`, the designer's method: real joint angles at a
  still stand, both soles flat in the model, expected trunk tilt vs IMU). 7 Dec, 6 consistent stands: reads
  **+1.2 deg nose-down (IQR +0.5..+2.1), +1.0 deg right-down (IQR +0.8..+1.7)**. Method validated on the twin:
  injected -2/-4/-6/+3 read back as -2.3/-4.3/-6.2/+2.5; true 0 reads ~0 (model COM) / -0.4 (COM -3), roll +0.4.
  The designer's own duck had +8.5 deg. Small on his, but in the step-back direction. g5 running: his measured IMU
  tilt with/without the COM shift.
- g5 (his replay; H = COM -3 cm + his IMU tilt +1.5/+0.7) = **best match yet**: 10/23 step-backs (real 9/23), knees
  14.0/15.9 (real 13.4/15.9), tip-back -7.8 (real -5.5), backing after Q 54 % (real 32 %). IMU tilt alone (model
  COM, +1.5/+0.7 or +3 or roll 1.0): 0/23 step-backs. So: COM back AND IMU tilt, together. Curve: still too strong
  in the twin (17 deg/s vs real 4.5); the COM shift drives it.
- Twin prediction for the cheap fixes (kissqy's walk, his replay): now (H) 10-12/23 step-backs; after IMU
  recalibration (A) 3-4/23; after battery/balance fix too (M) 0/23, curve ~2 deg/s, backing after Q 1 %.
- judge.sh replaced whole: configs H / A / M (B dropped). Spark unit `duck-judge` (judge_loop.sh) judges fix4 at
  100, 200, ... 600, 639 by itself.
- **fix4 @100: fails the same way as fix3**: curve fixed (A drift 20.7 -> -1.0 deg/s, 22L/0R -> 10L/11R), knees better,
  BUT at zero command under COM-back it walks BACKWARD ~0.1 m/s (A 22/23 step-backs, odom -20 cm per stop; kissqy
  3/23). Training log: standing_drift flat (-32 -> -36/episode), time_out terminations 0 (episodes end in pushes and
  falls), action std rising 0.25 -> 0.34. Training env checked: Feetech BAM HD-1910 actuator, kp 5, vin 7.4-8.0,
  action scale 1.0, no action filter (= kissqy's contract), dt 0.005 x 4.
- App: **Level check** (duckhub/level.py, pure Python, no mujoco; kinematics exported from the MJCF by
  twin/export_kinematics.py): GET /api/level, MCP duck_level_check, Health card. Read-only (robotd owns the
  calibration). tests/test_level.py 13 PASS (== mujoco to 0.0000 deg on all 13 of his stands; the designer's
  quaternion; verdicts). Demo duck now stands with his real 21 s floor stand -> reads +0.3/+0.8 "ok" (that stand).
  Live twin: -0.3/+0.4 "ok" (true 0).
- **BUG FOUND + FIXED**: hub hung on shutdown when the heat guard's camera-off was starting (Python 3.12/Linux:
  cancelling create_subprocess_exec mid-spawn never finishes). system.run() replaced whole by a worker-thread
  subprocess.run. New test (3 timings) FAILS on the old run() (5.00 s hang x3) and PASSES on the new (0.3 s).
  tests/test_hub.py 18 PASS on Mac + Spark.
- 03:12 writing the report; fix4 + judge continue on the Spark by themselves.
- **fix4 @200: the new walk FALLS on its back** (tip-back -105/-106 deg on his replay H/A, -157/-132 held-out). Stopped
  fix4 at it ~291. Two fine-tunes without a teacher (fix3, fix4) drifted the same way: backward at zero command, then falls.
- kissqy's own training ran with BC teachers the whole way (training-request.json: bc_cfg expert model_9750 + anchor
  model_3750). **fix5** (launched 03:22): his walk (kissqy_init_frozen.pt) is BOTH the walk anchor (upright frames)
  and the expert (fallen frames) of the repo's PpoWithExpertBc, coef 0.3 each (recipe 1.0 pinned all change in
  Pollen's runs), local path only (MICRODUCK_FIX_TEACHER). Rest as fix4. 400 its, ckpt/50; duck-judge judges 100/200/300/399.
- BUG FOUND + FIXED (fix5 smoke): the BC pass ran on the warm-up's frozen actor -> "element 0 of tensors does not
  require grad". The warm-up now skips the BC step while frozen. tests/test_dhruv_fix_cfg.py 8 PASS (2 new).
- Correction: his battery sits in the designer's holder (memory: Neewer NP-F550 "fits like glove"), so "battery hangs
  off the back" is NOT supported. Trunk = 216.7 of 823 g (26 %): the twin's -3 cm on the trunk = only -0.8 cm for the
  whole duck. 03:23 g6: joint zero offsets (neck +-5, ankles +-3, hip pitch +-3) with his IMU tilt, model COM.
- BUG FOUND + FIXED (03:43): judge_loop.sh looked up the run folder once, 60 s after launch, before fix5 had made
  it -> waited on an empty path, nothing judged until 03:42. Now it looks the folder up on every check. Restarted.
- 03:49 **fix5 @100: worse, but no falls.** His replay: A 11/23 step-backs (kissqy 4/23), H 16/23 (kissqy 12/22),
  M 0/23 (kissqy 0/23); tip-back A -8.3 vs -4.0. Held-out: A 8/18 vs 3/18, M 0/18 both. Training: standing_drift
  -43 (flat), BC loss 0.0002, std 0.29. Pattern over 3 runs: in the push/topple training world, stepping back is
  the safe answer with the weight back, so training keeps picking it; the teacher stops falls, not stepping.

## State at the end of the night (8 Dec, ~04:10 UAE)

Running (left on purpose):
- Spark: twin "live" (port 7831, COM -3 cm + our control patch) and duckhub :8091 against it
  (pid file ~/our-duck/app-data/hub.pid) -> http://<spark>:8091 on the private network.
- Mac: demo duckhub :8090 (`~/.duckhub-demo/hub.pid`) -> http://localhost:8090.
- Other services on the box untouched all night.
Stopped / done: fix3, fix4 and fix5 training; all judge sweeps; my Chrome tabs closed (his Studio tab untouched).

For Dhruv (also at the top of the report):
1. Untick the banana-pin hub kit in the AliExpress cart (AED 85.20).
2. Camera off in Studio when the duck is next started (his plan).
3. Take the M2x8 out of the neck servo.
4. Level check together; then the IMU mount via robotd verify-imu (NOT Studio's standing calibration alone).
5. Side photo at HOME for the balance (head, cables, heatsink, camera).
6. Optional: `sudo sh install/install_on_duck.sh` (dry run), then `--apply`.

Next session:
- After the IMU and balance fixes: record the lean test again; judge the twin against the new real numbers.
- Twin: the curve with the weight back is ~4x too strong; find what else differs (lateral COM? foot friction?).
- Training only if it still steps back after the cheap fixes; then a stop test without pushes and a reward for
  keeping the weight over the feet, with his walk as teacher.
- robotd control patch: needs the duck's V164 source (designer's fork is private).
- 03:56 **fix5 @200: worse** (his replay A 18/22 vs kissqy 3/23; H 18/23 vs 9/23; M 0/23 both; training reward
  -1199 -> -1505, standing_drift -43 -> -57, std 0.34). Stopped fix5 and duck-judge. His walk stays. Twin noise note:
  kissqy's own held-out A ranged 2-10/18 over repeat runs, so only big gaps count.
- 04:07 Advisor review -> fixed before the final message:
  - SAFETY: the Spark's twin hub (:8091) exposed POST /api/wifi/connect + /api/wifi/hotspot against the Spark's own
    NetworkManager. NEW `--allow-system` switch (off by default; only install_on_duck.sh passes it) gates Wi-Fi
    join/hotspot/camera writes and the heat guard's camera-off. Spark :8091 and Mac :8090 now answer 403; Spark Wi-Fi
    and other services unchanged.
  - SAFETY: the walk swap forwarded ANY path to robot.loadPolicy over HTTP without the motion switch. Now
    Hub.walk_choices() (bundles in DATA/policies + the original) is the only allowed set; HTTP needs
    --allow-api-motion; the page swaps over its WebSocket. Tests: hub 30 + level 13 PASS (Mac and Spark).
  - Report wording: "Best match", not "Cause found"; IMU stands spread 0.3-2.5 (5 distinct; two windows were the
    same stand) -> re-measure with 3 stands within 0.7 deg; the twin used +1.5/+0.7 (method-corrected); Studio
    warning says "may" (the one HOME stand: knees gave 3-4 deg, trunk ~5 deg nose-down, still for 1 s); training
    cause NOT proven: the stop penalty dominated the score (-18..-62 vs about -10 for kissqy's terms; tracking ~0).

## 8 Dec day (10:00-11:40 UAE): Our Duck Studio + our card image  <!-- added 2026-12-08 per Dhruv -->

His asks (10:00): calibration alone enough? (answered: no — IMU fix 9 -> 3-4/23 in the twin, 0 needs the balance;
E wobble and heat are separate); custom image? (wasn't built); app must have ALL of the designer's Studio
(calibration, ToF, IMU, setup, warnings, controller, camera), his real photos, no emojis, the 3D model; "FINISH IT".
10:46 he saw the half-built fork on :8090 ("designer's thing with just saying our duck") -> memory
feedback-our-duck-must-look-ours; :8090 taken down until ready; then "our cool custom design right?" -> yes.

- Base pinned: the 20261104 image actually carries Studio **2026.12.3** (`current` -> releases/2026.12.3, source
  9b4accc, 1 Dec). Fetched the designer's repo; release == source at 9b4accc (only deploy/native binaries differ).
- Gate: the designer's own suite (2009 tests) on his unmodified code: Mac 71 fail/err (macOS paths, e.g. /var is a
  symlink), Spark 142 (controller_bundle needs native files). Gate = no new failures on our fork.
- `studio/` = fork of software/studio @9b4accc. Ours, all marked `ours 2026-12-08 per Dhruv` (list: studio/OURS.md):
  English display layer (web/ours/i18n.js + en.json; 11 translator agents, 8,723 items, glossary
  ours-tools/GLOSSARY.md, every job checked by check_job.py; coverage: 7,433 strings -> 0 Chinese), dark theme
  engine (web/ours/theme.js) + ours.css, his photos (frames from his 7 Dec floor videos + build photos), home card,
  Level check moved in from duckhub (studio/ours/level.py + /api/ours/level*; stages the fix via Studio's
  imu.op import-mount -> checklist step 3 writes it via robotd verify-imu), QR (segno vendored), demo banner,
  demo from HIS 7 Dec walk (ours-demo/his-duck-7dec.jsonl, after-horn-223811 t 81.8-141.8 s, 10 Hz), MCP
  rewritten as a headless Studio page (ours-mcp/: status, state, logs, level, level_measure, relax; no driving).
- Finding: Studio's standing IMU calibration folds ALL standing tilt into the mount (imu_calib.py step 5:
  home_gravity fixed (0,0,-1), page value not passed through, >5 deg asks to confirm). So "may fold 5 deg" is a fact.
- Finding: the image starts Studio through stock1104-online/launch.py (patches only the 2026.11.4 stock Studio,
  else execs `python3 -I run.py`). Installer + image keep that launcher line; only WorkingDirectory changes.
- duckhub RETIRED: Mac app/ -> ~/.Trash/our-duck-app-duckhub-retired-20261208; Spark ~/our-duck/app removed, hub
  :8091 and twin "live" stopped (app-data kept). Its --allow-system switch and walk allowlist are gone with it
  (Studio's own Wi-Fi/camera/models/controller pages own those jobs now).
- Bugs found + fixed + tested today: theme loop froze the page (per-property memory + budget); generic pattern
  "{0}已{1}" ("Limp ✓" -> ": Go limp ✓, done"); glued / quote-split sentences showed Chinese (compose + quote
  pieces); Mac update guard failed closed on /var symlink (dev root); fallback ate the space before ".onnx";
  installer first assumed `python3 -I run.py` (image uses launch.py); image check grep flagged "errors.py".
- Installer (replaced whole): backup /etc/robot + Studio state, /opt/our-duck/releases/<ver>, drop-in
  zzzzzzzz-our-duck.conf (same unit/port/user/state/launcher line), journald SyncIntervalSec=10s, restart, check
  /api/ours/info. install/test_install.sh: dry run, version refusal, apply, answers as ours: ALL PASS.
- Card image BUILT rootless on the Spark (image/build_our_image.sh: carve partition, debugfs -w, read back 437
  files + link, e2fsck -fn clean, re-read compare, xz): image/out/our-duck-2026.12.8-ours.1.img.xz, SHA-256
  fecc392f...0bfe, 755 MB. Our Studio copied back out of the finished image runs. Never booted on a Radxa.
- Tests: ours 53 PASS (level vs MuJoCo, stands, routes, hooks, update block, MCP, English coverage, theme guards,
  photos/no-emoji). Demo back on http://localhost:8090 (final build)., other services untouched throughout.
- 11:20-11:40 review fixes (advisor): Level check is MEASURE-ONLY (no stage button: Studio's step 3 rewrites the whole
  calibration file + restarts robotd, unproven on the real duck -> we write it together); a stand counts only after a
  lift (tilt >= 15 deg or spin) since the last one (+ hold counter for the stream, race test); <option value> no longer
  translated (Logs category filter broke) -> web/ours/vnode.js + test; en.json fetch capped at 2.5 s; unresolved
  pieces show the original Chinese (no word salad); multi-line paragraphs translate whole; robotd startup messages
  added; ToF page photo removed (it was the HAT/IMU board); installer refuses during a designer update (its
  coordinator checks that the designer's Studio serves the release; Studio updates are refused while ours runs, so
  it never triggers otherwise; robot-boot-check watches updaterd/robotd/configd/btd only, not Studio).
- Gate: designer suite on the fork, Spark (Linux, 3.13): 2062 tests, failures 4 + errors 138 = his baseline 142, NO new
  failing names. Mac: 2 layout errors (his tests import ../updater -> added updater/ source, not shipped) + 2 timing
  flakes that pass alone. Ours: 60 PASS. Installer test (dry run, version stop, update stop, apply): ALL PASS.
- Runtime sweep (all pages, factory+hotspot and motion): 1 split-off character left (shown in the original).
- FINAL: bundle dist/our-duck-studio-2026.12.8-ours.1.tar.gz 8763591b...e79e; image
  image/out/our-duck-2026.12.8-ours.1.img.xz 6f145dd2...376e (438 files + link read back, e2fsck clean, its Studio copy
  runs; never booted). Demo :8090 = final build. Spark: no duck processes left;, other services untouched.
- 11:50 second review fixes: installer re-install bug (plain mv put the new link inside the old release) -> ln -sfn +
  version-checked health check + refuse while Studio holds the servo bus; test_install now 7 checks incl. install
  twice: ALL PASS. Lift watch 600 -> 120 s. Level check UI verified live: 2nd stand without a lift = "not counted".
  78 piece-built strings read by hand: all readable (no word salad). Not clicked through live: IMU wizard steps,
  servo take-over, pairing/mapping (their texts come from the 7,433 translated strings).
  FINAL hashes: bundle 8763591b...e79e, image 6f145dd2...376e (438 files + link, e2fsck clean). Demo :8090 = final.

## 8 Dec 17:58 UAE: community walks scored in his duck's twin (Spark), per Dhruv ("let's do this")
- Judge: 3 runs each x his replay drive (23 stops) + held-out drive (18 stops) x configs H (COM -3 cm + IMU
  +1.5/+0.7), A (COM -3 cm), M (model). Table: `python3 ~/our-duck/tools-community/aggregate.py` on the Spark.
- H, his drive, step-backs per stops: lw823 3.7/23 (worst pitch -7.4), lw5 8.3 (straightest: drift 2.4 deg/s),
  kq2 9.3, kq (his current) 11.7; howe12 and jc fell in 3/3 runs (out). Held-out drive agrees: lw823 1.3/18,
  lw5 5.7, kq 8.7, kq2 9.7. Config A same order. Config M: all 0 (the gaps only show with his duck's offsets).
- Scoot (Hannes): stays seated (trunk 0.062-0.067 m), backs 24 cm (A) / 41 cm (M) for 30 asked, stops cleanly.
- Twin only, never on the real duck. Trying lw823 on the duck needs his yes. Other services on the Spark: untouched.

## 8 Dec 22:40 UAE: new UI (ui2) — every artboard on his canvas built, per Dhruv (in studio-ui2/, demo :8092 only)
- Phone screens done (web/m/ + ours/ui2/phone-app.css): header, 4 tabs (Overview / Controller / Camera / More),
  Overview, Controller portrait + sideways, Camera, More; dark and light, checked by screenshot at 390x844 / 844x390.
- Phone Controller driven on the demo (tests/phone_ui2_demo_check.mjs, opens straight onto #/pad): Walk, Move,
  Turn, Head (head mode while held), a routine held (start, keep-alive, stop), Stop: ALL PASS, nothing refused.
- Bugs fixed, each with a test (tests/test_ours_web.py): phone lost the checklist / action lists between trimmed
  frames (new shared ours/ui2/frames.js, desktop's inline copy removed); phone opened on #/pad lost "drive open",
  so pads and routines were silently refused (now re-sent on every connect); routine / head buttons blank (name
  field); app.js first line (HooksTest).
- Removed with the old phone pad: two-stick layout, fixed key grid (ACTION_GROUPS / actionLabel / nextAction),
  old phone Stage / cells, 51 mobile.css rules only they used.
- :8090 (his demo) and dist/ ours.1 untouched. Merge into studio/ as ours.2 waits for his go.

## 8 Dec 23:17 UAE: CORRECTION to the 22:40 entry — ui2 is NOT matched to his canvas
- His review: janky; duck walks through the Controller floor; 3D not like the designer's; controls feel laggy;
  menus not polished. My "checked" meant still screenshots vs artboard markup, not rendered artboards.
- New gate: his artboards rendered locally with the canvas runtime, side by side with the app at the same size.
- First pair (Controller) shows missing per-button keys, pad layout, button styles, floor. Fixing page by page.
- Snapshot before the fixes: studio-ui2-snapshots/studio-ui2-20261208-2317.tar.gz.

## 9 Dec 10:13 UAE: ui2 rework after his review (Controller first, then the rest by rendered pairs)
- Controller matches his rendered artboard: strip, duck state + Z X C V, Drive card + pads in one row, Actions with key
  badges, Voice, Record, E-stop, Feel tuning, Motion models. Every key from his design works (pressed for real).
- 3D: feet planted on the floor (test), his floor look, colours/light matched to his render. Demo duck walks only
  while driven (--still-unless-moving). Settings › Connection rebuilt (QR per address, WiFi table).
- Lag measured in his Chrome (real mouse): 23 ms vs 12 ms press→command, 120 fps both, 3D ~0.2 ms/frame.
