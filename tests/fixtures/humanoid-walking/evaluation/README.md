# Four-course evaluation

For each training seed, score 30 attempts per terrain at a forward command of 1 m/s. Trial IDs match initial conditions across policies within each seed and course. The suite has no scheduled lateral pushes. Crossing the finish line upright before the timeout counts as completion.

[episodes.csv](episodes.csv) has one row per policy, seed, terrain and trial. A completed attempt has a 1 and failure code none. Otherwise the first stop reason is slip, trip, tilt or timeout. Speed and power are means over the observed portion of the walk. Slip is cumulative foot travel during stance in centimeters.

[summary.csv](summary.csv) weights every attempt equally, including early stops, for both completion and mean watts. The [failure tables](failures/) count only stops. The separate analysis CLI also computes power conditional on finishing. Keep the denominators explicit when comparing those reports.

## Session history

[Sessions](sessions.csv) maps each evaluation_id to its training run, checkpoint and UTC start and finish. Each session covers 120 attempts. We evaluated the first six policies together on November 12 after freezing the protocol. Subsequent jobs entered the evaluation queue as they finished. The [review recordings](../videos/README.md) follow a separate schedule.
