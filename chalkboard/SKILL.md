---
name: chalkboard
description: Use Chalkboard to inspect, create, or edit boards, arrange files and notes on a canvas, or open a board viewer in the current project.
---

<!-- Managed by chalkboard setup -->

1. Find `.chalkboard/AGENTS.md` in the current repository. Start in the requested working directory and check its parents up to and including the repository root. Use the nearest match. If none is found, search within this project for that path, including hidden and Git-ignored files. If several match, ask which workspace to use.
2. If no guide exists or Chalkboard reports that the workspace is uninitialized, stop and tell the user to run `chalkboard init` in the intended project directory.
3. Read the selected `.chalkboard/AGENTS.md` **in full** before doing any board work. Follow its instructions to complete the user's task. Run commands from the directory containing `.chalkboard/` or pass that directory with `chalkboard -C`.
