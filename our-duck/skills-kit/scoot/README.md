# Backwards Scoot

Scoot backs the duck up while it stays on its seat. This kit contains the pinned upstream policy and a reproducible trial on your HD-1910 twin. A hardware button requires a seated-only entry path that the installed Studio does not provide.

[Play the seven-second simulation](Scoot%20simulation.mp4). The clip shows the heading-corrected two-second scoot, with the seat settling and handback visible.

## What the twin did

| Trial at −0.05 m/s | Back | Sidestep | Heading change |
| --- | ---: | ---: | ---: |
| Six seconds with heading feedback | 45.2 cm | 1.5 cm left | +1.4° |
| Six seconds with zero yaw command | 20.3 cm | 30.2 cm right | +114.8° |
| Six seconds with heading feedback and a 3 cm rearward trunk COM shift | 8.7 cm | 3.1 cm left | +60.5° |

The six-second trials started on the SIT keyframe. They used the upstream target mapping and stopped at zero twist. The shifted COM was a sensitivity check. Peak pitch reached 34.2° in that case. All trials stayed below the 95 mm seated-height threshold and below the 45° roll or pitch fall proxy.

The two-second handoff trials start with the same SitStand ONNX seen on your duck. They give SitStand two seconds to settle on the seat, run Scoot, switch Scoot to zero twist for 1.2 seconds, then return to SitStand. With the field-like filters and zero yaw command, the duck backed 13.1 cm and turned 33.8°. The model author’s yaw correction of 0.03 rad/s per degree, limited to ±0.3 rad/s, gave 13.5 cm back and a 2.8° heading change. Each filtered trial clipped 51 joint target values while moving. Both stayed seated at handback. [Full simulation measurements](simulation-results.txt)

The twin runs at 50 Hz with 823 g body masses, HD-1910 BAM at P5, a 30 ms actuator lag and all collision geometry enabled. The filtered variants approximate the 0.5 head and 0.7 leg low-pass settings and separately observed action scales of 0.9437 for SitStand and 1.0208 for an imported action. They use joint ranges from the twin as the clamp limits. Those measurements came from separate control periods on December 11. Results cover local policy inference, simulated physics and an in-process handoff. Hardware execution and the installed native controller’s sequencing are still unverified. [SitStand telemetry, line 83](../../../19%20Floor%20Baseline/2026-12-11/keyboard-ui-bus-163401.jsonl) · [Imported-action telemetry, line 1](../../../19%20Floor%20Baseline/2026-12-11/recovery-and-stance-153808.bus.jsonl)

## Why Studio needs its own Scoot button

Your Studio 2026.12.3 generic skill handler requires a driving posture and rejects `sitting=true`. The action designer uses the same gate for named skills and aborts a policy step outside the driving posture. Your native build is `replica-imu-verify-control.48`, API 43. Its release record identifies source commit `eecac1878136d3188370a5f6460b7d0521cf845d`, which was unavailable for review. The later local native source selects a running named skill ahead of the seated latch and then returns to that latch. Verify the same behavior against the installed build before enabling the button. [Installed Studio skill gate](https://github.com/fanhao375/microduck-replica/blob/9b4accc967e1d7b90bee81684221356a2c105801/software/studio/studio/pad_drive.py#L1709-L1725) · [Installed Studio action playback](https://github.com/fanhao375/microduck-replica/blob/9b4accc967e1d7b90bee81684221356a2c105801/software/studio/studio/pad_drive.py#L2077-L2146) · [Native release record](../../../02%20Repositories/microduck-replica/docs/%E5%8F%91%E5%B8%83%E9%AA%8C%E6%94%B6-20261104.md) · [Later native control source](../../../02%20Repositories/Microduck-kissqy/microduck-hd1910/firmware/robotd/src/control.rs)

Give Scoot an explicit seated-only entry in Studio and in the controller. Enable it only while fresh IMU and joint telemetry confirm a stable seated SitStand hold, normal torque and an idle controller with neutral movement input. Reject standing, rising, fallen, still settling, stale, relaxed and concurrent movement states. Keep the seated latch through the move and verify that releasing the button or reaching a short cap commands zero twist and returns to SitStand. Maintain heading feedback during motion. Confirm that Stop and Relax cancel safely, that holding a key cannot retrigger it, and that a lost client cannot leave it active. Recheck the handoff, filters, yaw cap and calibrated joint limits with the exact native build before a hardware trial. The pinned source package is ready for this integration step. A generic standing action archive would allow the wrong entry pose.

## Policy and reproduction

Hannes von Essen’s Apache-2.0 `microduck-backwards-scoot` policy takes a 61-element float observation and gives 14 joint actions at 50 Hz. Its training used Dynamixel XL330 actuators at vx −0.10 to +0.06 m/s, vy zero and yaw rate ±0.3 rad/s. It holds the seat at zero twist. The supplied 14-joint order and position offsets match the HD-1910 twin’s exact HOME vector with the mouth excluded. The published action mapping adds the output directly to those offsets. The installed Studio's action application path rejects a deployment-contract sidecar, so export alone cannot select a passthrough target filter. [Pinned upstream model page](https://huggingface.co/HannesVonEssen/microduck-backwards-scoot/tree/f7b5fd988fbf1463ec212a4b9921a640eb9d06b5) · [Policy configuration](upstream/config.json) · [License](upstream/LICENSE) · [Installed Studio action application](https://github.com/fanhao375/microduck-replica/blob/9b4accc967e1d7b90bee81684221356a2c105801/software/studio/studio/models.py#L1194-L1202)

- Scoot SHA-256 `068569fb2a3972fef41138c8060c04a00df912476433af7c973403079d25890d`
- SitStand SHA-256 `1c94934c6421ec72ed48079cea74966868a7a59f7d732e0207d0f7bdaeed3c50`

From this folder, with `uv` installed, run the CPU test against the existing Microduck Lab twin and model checkout.

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python 'mujoco==3.17.0' 'numpy==2.5.4' 'onnxruntime==1.31.1' \
  'better-actuator-models @ git+https://github.com/Rhoban/bam.git@62bd8ce12154340be97e06f7f41a0ca8f116d967'
.venv/bin/python simulate.py
```

To render the same preview with a fixed camera, install FFmpeg and run `.venv/bin/mjpython simulate.py --video "Scoot simulation.mp4"` on the Mac.
