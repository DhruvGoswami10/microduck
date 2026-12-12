# Not in this repo

<!-- written 2026-12-12 per Dhruv. Replace whole when it changes. -->

Everything below exists in the lab folder on the Mac. It was left out on purpose.

| What | Size | Why |
|---|---|---|
| The designer's compiled programs and detection models (`deploy/native/`: motor driver, camera, gamepad, Bluetooth and autonomy programs, duck and person detectors) | 73 MB | His programs, not ours to re-publish. The person detector is AGPL-3.0. Fetch his signed package with `tools/get_designer_release.sh` |
| The designer's unpacked 2026.12.9 package | 92 MB | Same reason; same script |
| Headstand model files (6 policies and Pollen's stand policy) and a compiled test library | 14 MB | The headstand project publishes no licence. Sources and hashes: `our-duck/skills-kit/yoga/sim-models/sources.json` |
| The designer's card image and our own card image | 837 MB, 755 MB | Too big for git. Ours has never been booted |
| The built install bundle for the old app (`dist/*.tar.gz`) | 9 MB | A build output for app 2026.12.3; the duck now runs 2026.12.9. Do not install it |
| Raw recordings of the real duck (`*.jsonl`) | 690 MB | In the release as one compressed file |
| The duck's full system logs of 7 Dec (`duck-logs-220932/`) | 1 MB | They hold network details of the home network |
| Print files, CAD and board files (3MF, G-code, STL, STEP) | about 2.1 GB | Derived from other people's 3D models. Their licences have not been read file by file yet. Planned as a second push |
| Photos and video for social posts | 1.9 GB | Raw phone footage |
| Other people's repositories used for reference (Pollen's training code, the designer's repo, the servo model) | 834 MB | Linked in the README instead |
| An unposted draft question for builder chat groups | | A draft, and out of date |
| Old interface snapshots, caches, Python environments | | Not source |
