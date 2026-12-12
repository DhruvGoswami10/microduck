# Headstand on the duck’s processor

On 12 December 2026 the Radxa Zero 3W ran the seven pinned networks and the nine-stage sequence in a separate simulator program. The program has no motor interface, startup service, or gamepad binding. Studio’s Handstand remains the separate balance action that starts with the duck already inverted.

## Results from standing

The Mac supplied simulated motion and contact readings. At every simulated step the Radxa selected the stage, ran its network, and returned its 14 outputs to MuJoCo. The evaluator checked the stage selection independently. Each run covered 18 simulated seconds. Network transfer time affected wall-clock runtime only.

| Physics | Starts | Completed first headstand hold | Completed all nine stages |
|---|---:|---:|---:|
| [Original preview, seed 1](preview-board.txt) | 1 | 1 | 1 |
| [HD-1910, 20 ms modeled delay](hd20-board.txt) | 4 | 0 | 0 |
| [HD-1910, 30 ms modeled delay](hd30-board.txt) | 4 | 3 | 0 |

At 30 ms, two attempts fell backward during the first recovery. One stalled during the first kick-up. One reached both feet near the end but missed the required stable return. The HD-1910 trials used an estimated mass distribution totaling 823 g, an M6 servo model at P5 and 7.85 V, and seed 0. They do not measure the physical duck’s actual timing, contact forces or balance. The earlier Mac-only tests used a different inference runtime and gave one complete run in eight.

## What the processor checks establish

[Native validation](preflight.json) passed for all seven models. In a separate [replay](replay.json) of the successful preview, the processor saw the 900 original observations and simulated conditions, selected the same stages and reproduced the 14 network outputs within 0.000012 absolute error. The physics trials above ran with new outputs at each step. Replay by itself cannot predict whether the physical duck will balance.

The [original simulator](https://github.com/zachgarner/microduck-headstand#results) uses [contact checks](https://github.com/zachgarner/microduck-headstand/blob/ffc7148033e18a381395d8398bdfc96b702d7ba7/tools/eval_checkpoint.py#L35-L93) to distinguish balance on the head from support by a foot. The installed controller reports orientation and joint positions but lacks those separate contact readings. A physical controller would need to verify those conditions or validate a reliable substitute and handle a stalled kick-up or recovery before attempting an unassisted move.

## Files

The program lives on the duck in `/home/radxa/.local/share/microduck/yoga-sim-ffc71480`. From that directory, `python3 runner.py --replay` repeats the recorded input check locally. It has no connection to robotd. The native validator was run separately. There is no automatic start.

The Mac copy includes the runner, Linux ARM64 library, source, checksum lists, reference inputs, simulation traces, and evaluation summaries. The pinned models are one directory up in `sim-models`. The library was compiled with Zig 0.16 for Linux AArch64 against the [ONNX Runtime 1.21 C interface](https://github.com/microsoft/onnxruntime/blob/v1.21.0/include/onnxruntime/core/session/onnxruntime_c_api.h) and loads the duck’s existing 1.28.0 library. The Mac evaluator wrapper in `trace.py` uses the original pinned checkout and simulator environment described in the [yoga notes](../README.md).
