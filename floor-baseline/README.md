# Floor Baseline

Added 7 Dec 2026 per Dhruv. Rewritten whole the same day: the carpet is only at the office.

Records the duck's own sensor feed during the floor runs (office carpet, office floor, office table) and saves it on this Mac, so nothing is lost if the battery comes out. This is the "before" baseline for the carpet work.

## What it does on the duck (read-only)

- Reads robotd's state feed (the same one the Studio page uses): body tilt, joints, walk command, falls, loop timing.
- Runs `robotctl health` at the start and end (battery, motor and CPU temperature).
- Reads the CPU temperature and clock once a second.
- Copies the robotd journal for the run.

It sends no commands and writes nothing on the duck.

## Network: the phone hotspot

At the office the duck can't be seen from the office Wi-Fi, and this Mac must not join the duck's own hotspot. So the duck and the Mac both join **his phone's Personal Hotspot**.

**One-time setup, at home:**
1. Turn on the phone's Personal Hotspot, with Maximize Compatibility on.
2. In Studio's Wi-Fi page (from the Mac, duck on home Wi-Fi), pick the phone's hotspot. He types the password himself. Studio saves it next to the home Wi-Fi; it only forgets a network whose password was wrong (`studio/net.py`).
3. Put the Mac on the phone's hotspot and run `./record.sh check`. This proves the path.
4. Turn the phone's hotspot off. The duck goes back to the saved home Wi-Fi.

**At the office:**
1. Phone hotspot on **first**, then turn the duck on. If the duck starts first, it opens its own hotspot and only looks for saved Wi-Fi again after 5 minutes with nobody on it (`microduck-netcheck`).
2. Put the Mac on the phone's hotspot. While it's there, the Mac is off the office network.
3. If `duck-7c42.local` doesn't answer on the phone network, find the duck's 172.20.10.x address and run with `DUCK_HOST=<ip>`. The saved key is still checked (HostKeyAlias).

## Use

| Command | What it does |
|---|---|
| `./record.sh check` | 30 s test first, duck still. Compares the control loop with the logger off and on. |
| `./record.sh carpet` | Records one run (any name: `carpet`, `floor`, `table`). Saved as it arrives. |
| `./record.sh stop` | Ends the run, copies the journal, prints GOOD or REDO. |
| `python3 check_log.py --compare <date folder>` | Checks the runs can be compared with each other. |
| `python3 test_logger.py` | Tests against a fake duck (14 checks). |

## Each run, same order on every surface

1. Say the surface name at the start.
2. Stand still for 10 s (this gives the lean reading).
3. Sit, then stand (a mark that shows in both the video and the log).
4. Do the moves.
5. Say "done".

## Files per run

`<date>/<surface>-<time>.jsonl` (the feed), `.health-start.txt`, `.health-end.txt`, `.journal.txt`, `.check.txt`. Times are UAE.

## Good enough to keep

- No feed gap over 0.5 s.
- About 50 frames a second.
- At least 20 s long.
- Same walk policy in every run.
- Battery at the start within 0.3 V across runs.
- No run on a throttled CPU while the others aren't.

## If the phone hotspot fails

Backup: the duck saves the log on its own SD card at the office, and it gets copied at home. This needs his OK first, because it adds a start-up entry on the duck. It also gives no GOOD or REDO on the spot.
