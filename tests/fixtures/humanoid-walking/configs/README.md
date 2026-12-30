# Experiment register

Each row in [catalog.csv](catalog.csv) has a matching JSON file under policies/. The runner takes clearance in meters. The register uses millimeters for discussion at design reviews. All runs use 2,000 updates and seeds 11, 23 and 47.

| Block | Policies | Comparison |
| --- | --- | --- |
| Capacity | 01–03 | Wider network or four observation frames against the same floor baseline |
| Robustness | 04–06 | Widen the plant distribution, then add an 80 N disturbance |
| Terrain | 07–09 | Switch only the training surface |
| Toe path | 09–12 | Hold stair training fixed at four swing heights |
| Effort | 13–15 | Sweep the effort penalty with pushes enabled |
| Ablations | 16–18 | Remove history, randomization or pushes individually from 15 |

Policy numbers follow launch order. Use the terrain block for matched surface comparisons. The move from 06 to 07 changed several settings together.
