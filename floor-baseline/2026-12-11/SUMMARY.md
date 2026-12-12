# Live checks on the duck, 11 Dec 2026 (13:57-14:57 UAE)

> **READ FIRST (added 2026-12-12 02:55 UAE per Dhruv's ask to check Codex's session).** This file stops at 14:57 UAE on 11 Dec. After it:
> - The duck was powered on again at 15:28 and driven by Codex until 16:36 (about 30 more recordings in this folder).
> - **The left hip horn came off (about 15:48-15:57).** Plastic horn, enlarged screw holes, re-screwed by Dhruv, metal horns ordered. Every number in this file was taken before that, with that horn on. A loose left hip is now the first suspect for the falls to the left. Not proven.
> - After the re-screw, Dhruv's own keyboard run at 16:34 (`keyboard-ui-163401.jsonl`): 33 s of forward driving at full command with no walking fall; right knee still about 6 deg short of the left (-10.2 against -16.1).
> - **12 Dec 02:08-02:14 UAE: the duck's software was changed** (Studio 2026.12.3 to 2026.12.9, motor driver control.48 to control.69, installed by Codex with Dhruv's "approved"). Everything in this file is on control.48. No walk has been recorded on the new driver.
> - So "Checks that would settle them" at the end is out of date, and the WeChat draft next to this file should not be posted as it is.

<!-- replaced whole 2026-12-11 15:45 UAE per Dhruv: corrected after a cross-check of the raw logs;
     last three sections rewritten 15:57 UAE after the simulator cross-check.
     Time labels corrected 2026-12-12 02:55 UAE: I had written 16:15 / 16:40 / 16:45, one hour ahead of the real clock.
     The first version (15:00) had wrong statements; they are listed under "Corrections". -->

Read-only recordings made from the Mac over ssh while Dhruv handled the duck. Nothing was changed on the duck.
It ran the designer's software as installed (Studio 2026.12.3, robotd build replica-imu-verify-control.48,
walk model 1cbf8730, soft walking gains P5 / D0).

## Files
| File | What it is |
|---|---|
| `tray-135707.*` | First 47 s; the duck's main program was restarted from the Studio page, which cut it |
| `tray-in-135916.*` | Duck lying on its back in the calibration tray, motors off, six seatings |
| `knees-140802.*` | Both knees moved by hand to their end stops, motors off, two rounds |
| `imu-poses-141941.*` | IMU in several poses: on its back, sitting, upside down |
| `stands-142822.*` | The four stands (two facing each way) for the IMU mount |
| `measure-143650.*` | 14:37:12-14:47:08. Standing hip measurements, then a 61 s walk at 14:44:31 |
| `bus-*.jsonl` | Servo status once a second (current, effort, speed, temperature, volts, timeouts) |
| `hip-measurements.txt` | The 10-second measurements as printed |
| `final-145635.duck.txt` | Last read of the duck before power-off: health, and its own log 14:32-14:56 UAE |
| `wechat-question-draft.md` | Draft question for the WeChat groups, Chinese and English |

`*.jsonl` = the duck's own state feed. `*.health-*.txt` = `robotctl health` at start and end.
`*.journal.txt` = the main program's log for that run. The duck's clock is UAE + 4 h.

## Measured standing still or by hand
- **IMU mount:** 0.4 deg nose-up, 0.1 deg right side down, with the floor's 0.65 deg slope taken out
  (5 long stands fit within 0.34 deg). Level within half a degree.
- **IMU sensor:** gravity length 1.000 in every pose. Turn-rate offset while still: roll -0.85, pitch +0.2,
  yaw -0.1 deg/s (same on 7 Dec). In the simulator this offset changes nothing.
- **Knee zeros:** by hand, motors off, both knees stop at the same angles: -121 left / -122 right one way,
  65-67 both the other way. Both pass freely through the whole range, so there is no hard block.
- **Knees standing on two legs, motors on:** sag 2.1 deg left, 2.0 deg right; current 40 / 47; 33 C both.
- **Hip tilt joints standing:** they settle 0 to 3 deg off target, differently each time (right 1.0, 3.1,
  0.1 deg off in three measurements; left 0.3, 0.3, 1.4). The 3.1 deg case drew three times the current (72).
  Eleven seconds before the walk the right hip tilt was back on target (0.1 deg off).
- **Tray:** not a valid zero reference with the rubber soles on (feet and head do not seat).
- **Heat:** 52 C to 82 C in five minutes on its back in the tray; 79-85 C for the rest of the session.

## The walk at 14:44:31-14:45:32 UAE (inside `measure-143650.jsonl`)
Brain 83-85 C, battery 7.2-7.7 V under load, servos 32-35 C, control loop 50.0 Hz with 3 missed ticks.
- One clean forward walk of 5.3 s, 58 cm by the duck's own odometry (0.11 m/s of 0.30 asked).
- **Three real falls, each 0.7-1.2 s after forward was released** (the fall flag tripped 8 times; the other 5
  were during get-ups):
  - 14:44:59: onto the left side. The left lean (12.4 deg; earlier steps 6-9 deg) had already hung for 0.3 s
    before the release.
  - 14:45:07: backward first, then left. Fully after the release.
  - 14:45:23: left and backward. The lean grew to 20 deg while turn-left was still held, 0.3 s after forward
    was released.
- **Right knee, split by direction** (all servo logs of 7 and 11 Dec pooled, one reading a second):
  - bending (foot lifting): 101 deg/s with current 20. The left: 88 deg/s with current 45. Free.
  - pushing (leg carrying the duck): 31 deg/s with current 161. The left: 48 deg/s with current 29-56.
  - reach per step: right -8.3 to -10.6 deg, left -12.4 to -17.1 deg, asked about -30 deg on both.
    Both knees stop short (the gains are soft); the right stops about 5 deg shorter and draws 3-4 times more.
- Joints miss their targets by the same amounts as on 7 Dec (knee 15.5 / 16.3 deg, hip pitch 6.5 / 7.5,
  ankle 8.4 / 8.4, hip tilt 3.6 / 4.8, left / right).
- Across six walk recordings (five of 7 Dec, this one) the right hip tilt angle and the body's sideways lean
  move together (hip tilt -8.1 with lean +1.7 ... hip tilt -6.1 with lean -2.1). Which causes which is not shown.

## Servo bus
- **Right leg (ids 10-14):** +48 timeouts from 14:12 to 14:47 (id 11: 16, id 12: 13). **Left leg: 0** in the
  same 35 minutes (its 7 / 7 / 1 all came before 14:12). 7 Dec, cool: 2 on the right leg in 59,000 reads.
- **Five checksum errors, all on right-leg ids** ([11] three times, [10, 13] twice), 14:23-14:43 UAE.
- Supply voltage on the right leg equals the left leg within 0.01 V, also under load.
- **Servo 33 (head roll):** 278 of its 310 timeouts came between 13:58:45 and 14:04:25, with the duck on its
  back and the camera stream on. The camera was turned off at 14:03:57 and the rate fell from about 1 a second
  to almost none within 20 s, in the same posture. Then 32 in 43 minutes.
  Servo 33 also reads 0.2-0.25 V lower than every other servo at the same instant.

## After the recorder was stopped (14:47:08 UAE): NOT recorded
A second walk and the sit / stand toggles came after the recorder was stopped, so there is no joint data for
them. `final-145635.duck.txt` holds the duck's own log for that time and its health at 14:56:43:
- 14:48:47 motors on, home pose. 14:49:04 walk enabled.
- 14:50:22-14:51:36: the fall flag tripped 9 times (it trips at about 60 deg of tilt, so handling counts too).
- 14:53:20-14:53:58: 10 sit / stand toggles in 38 s, some 1-2 s apart.
- 14:54:15-14:54:28: the fall flag tripped 4 more times, the last for 8 s.
- 14:54:37-14:54:43: 12 "joint targets clamped" lines. 14:55:02 motors off.
- Five single "IMU not ready or stale" reads between 14:47 and 14:56.
- Health 14:56:43: healthy, loop 50 Hz, 369 missed ticks in total, battery 7.56 V (60 %), motors 40 C max, brain 80 C.

## Corrections to the first version of this file and to what was said during the session
1. "Nine servos timed out once the board was hot, so heat hurts the bus": wrong. See "Servo bus".
2. "Servo 33 times out 0.6 a second lying still; 300 in the stands run": wrong, a running total was read as
   growth. See "Servo bus".
3. "Three falls, all onto the left side, two of them while a command was still on, so not the stop problem":
   overstated. All three came 0.7-1.2 s after forward was released, and one went backward first.
4. "The right knee drags when it moves": too broad. It is free when bending and short only when pushing
   under the duck's weight.
5. "It curved right today, left on 7 Dec": one 5-second stretch. On 7 Dec single stretches ranged from
   26 deg/s right to 40 deg/s left. No conclusion.
6. The recording ended at 14:47:08, not 14:46:45.

## Simulator cross-check, about 15:50 UAE (first labelled 16:40 by mistake): the short right knee needs no hardware fault
- **The walk is lopsided by itself.** Standing still with the walk on and no command it asks the right knee
  2.1-2.8 deg more bent and the right ankle 2.8-3.9 deg higher than the left: on the real duck, in the
  simulator, and when the walk model is fed a perfectly symmetric input.
- **Simulator, no fault in any servo, weight sitting 3 cm back:** knee push left -19.7 deg, right -11.2 deg
  (gap 8.4 deg, 7 of 7 runs). Real duck: -17 and -9.5. With the weight where the CAD model puts it the gap
  is 1.5 deg.
- Same body, other walks: the current walk without the filter 3.8-4.8 deg; Ley-WL's walk 9.2-9.3 deg;
  jerrycheng's about 0.
- Not matching: the real duck asks both knees the same push (-30 / -29); the simulator asks the right less
  (-21 against -25). The simulator does not record servo current.
- **So the right knee is very likely healthy: leave it alone.** This corrects correction 4 above and the
  earlier statement that only a weak right knee reproduces the pattern in the simulator (that was checked
  on one body only).

## Not explained
- Where the real duck's weight sits front-to-back (not measured; the simulator results depend on it).
- Why the falls come at the stop, and why mostly to the left.
- Why the right leg's bus errors appear today and were absent on 7 Dec.
- Whether servo 33's burst is caused by the camera stream or only happened at the same time (one event).

## Checks that would settle them
- Power off: the right-leg plugs and the neck cable to servo 33. Not the knee.
- The balance point of the duck, front to back, against the CAD model's.
- Next power-on, cold, recorder running until Dhruv says "off":
  1. camera on for one minute, then off for one minute, duck still (servo 33);
  2. a 60 s floor walk, filmed;
  3. the same walk with the filter off (changes a settings file on the duck: needs Dhruv's go).
