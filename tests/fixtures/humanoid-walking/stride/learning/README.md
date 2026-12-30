# PPO implementation

The actor and critic each see the last few proprioceptive frames. Their weights are independent so the critic can learn about rare falls without changing the actor's representation. The policy JSON controls tower widths and history depth.

1. Freeze input moments for a rollout. Sample each joint in Gaussian space and send its hyperbolic tangent to simulation.
2. Build returns before flattening time and worker axes. A terminal transition drops both the bootstrap and the residual trace.
3. Shuffle the rollout for several passes. Compute the likelihood ratio on the stored Gaussian actions. Both policies apply the same invertible transform, so its Jacobian cancels. The entropy bonus measures exploration before squashing.
4. Merge observation statistics once per update.

For playback, wrap the network and matching moments with `inference.WalkingPolicy`. Its input shape is `[batch, history * obs_dim]`. A reset repeats the first observation in every slot. See [collection](../training/collector.py) for the training path.
