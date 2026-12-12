# Yoga headstand

The requested pose is an inverted balance with the head on the floor and the feet up. This reference routine folds forward, kicks up with both legs together, holds, and rolls back to standing. It then repeats in a split, switches legs, and finishes standing. A forward roll is a different move. [Upstream project](https://github.com/zachgarner/microduck-headstand)

[Play the local simulation](Headstand%20simulation.mp4). This is the successful 18-second seed-1 recording from the ONNX run on this Mac. The duck was powered off.

## Checks completed here

- The duck's processor ran all seven models in a separate simulation program. It completed the original preview in reference physics. None of the eight simulated HD-1910 attempts with the processor controlling the simulated body completed all nine stages. Two fell backward on recovery. [Processor test and results](processor-test/README.md)
- Studio's installed Handstand balances after manual inversion. It cannot enter the headstand from standing. The earlier two-second supported trial confirmed the action started and stopped. Joint movement was unverified. [Studio action definition](https://github.com/fanhao375/microduck-replica/blob/microduck-software-v2026.12.9/software/studio/studio/more_motions.py#L90-L96)
- The seven ONNX files in `sim-models` matched their pinned published SHA-256 hashes. The simulator loader checks the 61-float observation and 14-float action shapes for each model.
- All four simulated standing starts at seed 0 reached the legs-together headstand. Three completed every stage and finished standing. One stalled on the first return to standing. [Four-attempt report](reference-onnx-evaluation.json)
- The separate seed-1 preview finished standing after all nine evaluated stages. [Preview report](reference-preview-evaluation.json)

These runs use the upstream reference physics. They do not model the measured timing, repaired servo horn, or contact conditions on the physical HD-1910 build. The author tested the original checkpoints in simulation. [Published evaluation](https://github.com/zachgarner/microduck-headstand#results)

## Hardware interface still needed

Studio’s named-action loader supports one model with timed commands. The headstand evaluator switches between networks only after measured posture and floor contact meet the next stage’s conditions. A hardware implementation needs a way to verify head contact, a bounded recovery path, and a check of head-shell and neck loading. A roll preset or a forced inversion does not provide those handoffs.

## Reproduce the offline check

Use the pinned reference checkout with its training submodule. In the existing Mac simulation environment, include the pinned BAM checkout on `PYTHONPATH` and install `colorama==0.4.6` in an isolated path if it is missing. The wrapper verifies the revisions and model hashes before running. [Upstream prerequisites](https://github.com/zachgarner/microduck-headstand#run-the-evaluation)

```sh
git clone https://github.com/zachgarner/microduck-headstand.git headstand-reference
git -C headstand-reference checkout --detach ffc7148033e18a381395d8398bdfc96b702d7ba7
git -C headstand-reference submodule update --init
PYTHONPATH="../../../02 Repositories/bam${PYTHONPATH:+:$PYTHONPATH}" \
  ../../../.source-venv/bin/python simulate_headstand.py headstand-reference \
  --episodes 4 --report reference-onnx-evaluation.json
```

Add `--episodes 1 --seed 1 --video "Headstand simulation.mp4"` to render the demonstrated scenario. The local wrapper uses the published ONNX exports and the upstream contact gates. [Model sources and hashes](sim-models/sources.json)
