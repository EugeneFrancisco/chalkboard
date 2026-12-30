# Short-lane simulator

Use this reduced model to check gait timing, action conventions and reward scales before allocating a large simulation job. It approximates ground contact by placing the lowest foot on a one-dimensional terrain profile. Stance motion drives forward speed. The pelvis has a damped roll and pitch response. This model cannot measure lateral recovery, toe collisions or hardware viability.

Start with `rollout.open_loop({"terrain": "ramp"}, 17)`. The iterator returns one record per 20 ms tick. A zero action follows the reference gait. Compare this trace with `rollout.trace` using the same seed and a policy callable. Reset consumes four independent streams for lane, body, perturbation and sensors, so changing push magnitude preserves the lane.

## Policy interface

`WalkingEnv(config, seed).reset()` returns a flat float32 vector. Keep the same environment for `step(action)`, which returns observation, reward, done and diagnostics. A ten-second episode ends at 500 ticks or on a fall. Check both `timeout` and `fell` on the final frame.

| Slice | Signal |
| --- | --- |
| 0–11 | Joint displacement from home (rad) |
| 12–23 | Joint velocity divided by 10 |
| 24–28 | Roll, pitch, their rates divided by 5, forward speed |
| 29–40 | Previous clipped action |
| 41–42 | Left and right contact |
| 43–46 | Phase sine and cosine, commanded speed, clearance |
| 47–51 | Elevations relative to the pelvis ground sample at 12 cm intervals |

Joint order lives in `robot.py`. Each residual in [−1, 1] adds up to 0.28 radians before actuator limits. Update `symmetry.py` when changing the observation layout.

## Experiments

- Set `terrain` to flat, gravel, ramp or steps. Inspect the preview in `terrain.py` before modifying obstacle spacing.
- Change `target_mps` and `clearance_m` together in the reference gait and reward via the environment config. Inspect signed `reward_terms` to separate tracking gains from energy savings. The effort penalty is `energy_weight` per 100 W.
- Sweep `randomization` from 0 to 1 to vary mass, friction, drive strength, sensor noise and command latency. A nonzero `push_n` adds one 120 ms horizontal disturbance between seconds two and five.
