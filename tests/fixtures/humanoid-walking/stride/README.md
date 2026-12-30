# From observation to review

[Simulation](sim/README.md) owns the joint convention, terrain and transition rules. [Learning](learning/README.md) maps observations to actions and updates the policy. Keep rollout collection and saving in [training](training/README.md) so that changes to the optimizer do not change the job format.

[Analysis](analysis/README.md) works on exported tables without a simulator. For a comparison against the original flat-ground run, use the following command from the repository root.

```sh
python -m stride.analysis --baseline p01_flat --out scratch/flat-review
```
