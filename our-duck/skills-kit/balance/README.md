# One-leg balance simulation

This kit contains Rémi Fabre’s public Flamingo Cycle network and its original model manifest. The network moves from standing onto either foot, holds, and returns to both feet. It reads 61 observations and writes 14 joint actions at 50 Hz. The three command values encode the lift flag, the support side, and a zero placeholder. The source model was trained for XL330 servos. [Model card and preview](https://huggingface.co/RemiFabre/microduck-flamingo-cycle) · [Pinned model files](https://huggingface.co/RemiFabre/microduck-flamingo-cycle/tree/a69e4f6103a70e355983eb5d4e919da76778a40f)

## Independent simulation check

The check uses the workspace’s `microduck_rl-skills` simulator at `81ea707f76cff2fdacac7e727343357c1f7c4a34`, its full-contact MuJoCo model and the BAM actuator model. The HD1910 case uses the workspace’s estimated 823 g mass distribution and Feetech actuator profile. Each trial starts independently in HOME at 7.4 V on a flat floor. The script waits two seconds, requests the lift, waits 1.5 seconds for the transition, scores a three-second hold, and requests a return to both feet. Hold scoring requires the intended support foot loaded, the lifted foot at least 10 mm clear, no other body support, and trunk tilt at or below 35°. A successful return maintains both feet loaded and tilt at or below 12° for the last half-second. [Raw results](sim-results.json)

| Simulated motors | Delay | Left support | Right support |
| --- | ---: | --- | --- |
| XL330 | 20 ms | 150/150 hold frames, settled | 149/150 hold frames, settled |
| HD1910 estimate | 0 ms | 129/150 hold frames, settled | 150/150 hold frames, settled |
| HD1910 estimate | 20 ms | 150/150 hold frames, settled | 150/150 hold frames, settled |
| HD1910 estimate | 40 ms | 56/150 hold frames, fell | 132/150 hold frames, settled |

At the nominal 20 ms on the HD1910 estimate, the median raised-foot clearance was 59.8 mm on left support and 55.6 mm on right support. Peak trunk tilt was about 27.5°. This confirms the pose and return in two nominal simulations. The measured-delay response, repaired hip, real foot contact and physical load capacity remain unverified. The 40 ms fall makes the public model sensitive to the very timing this estimate leaves open.

## Rerun on the Mac

From `Desktop/Microduck Lab`, use the existing Mac simulator environment. The script reads local files and runs MuJoCo on the Mac.

```sh
"06 Training/mac-sim/.venv/bin/python" "20 Our Duck/skills-kit/balance/validate_flamingo.py"
"06 Training/mac-sim/.venv/bin/python" "20 Our Duck/skills-kit/balance/validate_flamingo.py" --profile hd1910 --lag 0
"06 Training/mac-sim/.venv/bin/python" "20 Our Duck/skills-kit/balance/validate_flamingo.py" --profile hd1910 --lag 2
```

The HD1910 training workspace also has a task for a lower 10 mm lift and a three-second hold. That recipe has its own phase scheduler, uses a different side convention, and would need a trained checkpoint and a matching controller. [HD1910 training recipe](../../../02%20Repositories/microduck-replica/software/training/docs/balance-task.md)

`flamingo-cycle.onnx` is unchanged from the pinned author release, under Apache 2.0. Its SHA-256 is `df77929c39d7695092bdaf810c2075e20a9ba91abd8192b4073d3de593d56904`.

## Studio bench candidates

The two [bench ZIPs](bench-only/) package the same model under distinct action names. Studio 2026.12.3 accepted both in an offline fixture and kept both entries registered at different paths. The actual robotd 0.15.1 offline validator also accepted the ONNX. Each action requests a 4.5-second lift and hold, followed by a three-second zero-command unwind. The side in the filename is the foot on the floor. The ZIPs contain no automatic install or run instruction. [Import validation](bench-only/studio-import-check.json)

In a separate HD1910 simulation at 20 ms, the wrapped right-support action met all 150 hold frames. Left support met 138 of 150. Both settled on two feet during unwind and stayed settled after returning to the stock gait. That simulation used the saved stock `1cbf8730…` walking model, a 0.7 leg and 0.5 head target filter, and the estimated 823 g body. It does not model the repaired hip or certify the installed controller's timing, filters, gain changes, and limits. [Handoff results](bench-only/studio-handoff-sim.json)

The right-support preview shows the measured lift, hold, and return to both feet in the 20 ms simulation. [Flamingo simulation](Flamingo%20simulation.mp4)

```sh
"06 Training/mac-sim/.venv/bin/python" "20 Our Duck/skills-kit/balance/validate_flamingo.py" --profile hd1910 --studio-handoff
"06 Training/mac-sim/.venv/bin/python" "20 Our Duck/skills-kit/balance/validate_flamingo.py" --profile hd1910 --studio-handoff --side right --video "20 Our Duck/skills-kit/balance/Flamingo simulation.mp4"
```
