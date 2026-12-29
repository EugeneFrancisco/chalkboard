# Agent guide

## Repository and product boundary

This directory is the broad **Chalkboard development repository**. Product source, development tooling, documentation, and tests belong here. The installed product creates a **`.chalkboard/` directory inside a user's working directory**. That directory bundles the local program components and presentation state needed for that directory's chalkboards. Do not confuse it with this repository or put this repository inside a generated `.chalkboard/` directory. Exact packaging remains an open design decision.

A working Python/browser prototype now exists. Read [README.md](README.md) for setup and remote viewing and [docs/PROTOTYPE.md](docs/PROTOTYPE.md) for implemented scope and decisions. The remaining design documents describe the broader product target; do not assume all specified features are implemented.

The `prototype/word-excel` branch is for Office views and editing experiments. Flag unrelated requests before changing files so the work can continue on `main` or another appropriate branch.

## Where to read

All agents should start with [docs/DESIGN.md](docs/DESIGN.md), then read only the documents relevant to their work. Check [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md) before resolving an ambiguity.

| Agent or task | Primary documents | Additional documents when needed |
| --- | --- | --- |
| Coding: canvas, selection, gestures, undo | [INTERACTIONS.md](docs/INTERACTIONS.md) | [VISUAL_DESIGN.md](docs/VISUAL_DESIGN.md), [NODE_TYPES.md](docs/NODE_TYPES.md) |
| Coding: renderers and editors | [NODE_TYPES.md](docs/NODE_TYPES.md) | [INTERACTIONS.md](docs/INTERACTIONS.md), [ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Coding: remote preview and tunnels | [REMOTE_PREVIEWS.md](docs/REMOTE_PREVIEWS.md) | [PROTOTYPE.md](docs/PROTOTYPE.md), [ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Coding: CLI, server, persistence, filesystem | [ARCHITECTURE.md](docs/ARCHITECTURE.md) | [AGENT_API.md](docs/AGENT_API.md) |
| Coding: agent tools and integrations | [AGENT_API.md](docs/AGENT_API.md) | [ARCHITECTURE.md](docs/ARCHITECTURE.md), [INTERACTIONS.md](docs/INTERACTIONS.md) |
| Coding: UI and styling | [VISUAL_DESIGN.md](docs/VISUAL_DESIGN.md) | [INTERACTIONS.md](docs/INTERACTIONS.md), [NODE_TYPES.md](docs/NODE_TYPES.md) |
| Testing agents | [TESTING.md](docs/TESTING.md) | The domain document for the feature under test; [OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md) for unresolved expectations |
| Planning and design agents | [OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md) | The affected domain documents |

## Remote previews over SSH

When the user needs to open a server running on this SSH host, prefer an authenticated Cloudflare preview and give the complete public login URL. Use `chalkboard view NAME --tunnel --background --no-browser` so the preview survives the launching tool/terminal; retrieve its live link with `chalkboard preview status --board NAME`; follow [docs/REMOTE_PREVIEWS.md](docs/REMOTE_PREVIEWS.md) for setup and lifecycle. Public URLs expire/change, so always use the current command output instead of saving a hostname in docs. Use `python3 scripts/tunnel.py LOCAL_URL` for other local development servers with their own origin/authentication rules. Keep token values and current URLs out of tracked files. Permanent remote deployment remains separate. No China-specific overrides are currently installed; document any future travel workaround and its removal steps in the remote preview guide.

## Working rules

- Preserve the distinction between source files, file references, node instances, and chalkboard-owned content.
- Source file data stays in the source file. `.chalkboard/` must not become a duplicate store of referenced file contents. Board-owned text and shapes may be stored there.
- Moving, resizing, cropping, collapsing, grouping, or removing a node is a board operation. Removing a node must never delete its source file.
- Single click selects in board focus. Double click enters node focus/edit mode where supported. Selection and focus are different states.
- Use **window resizing** for changing a node's viewport and **scaling** for changing content size with the node. Images scale proportionally. Other nodes use window resizing.
- Maintain one shared command path for human UI actions and agent actions. Avoid implementations that require agents to edit state files directly.
- Keep macOS and Linux compatibility, responsive interactions, and file integrity central to implementation choices.
- Visible UI text must add useful information. Avoid redundant instructions such as “Drag to select an area” beside crop controls; see docs/VISUAL_DESIGN.md. Prefer the visual interaction itself and accessible icon names.
- Requirements are documented separately from proposals. Do not present unimplemented commands or proposed schemas as working features. Record consequential decisions and update the affected docs when they are settled.
- Testing agents should use isolated fake directories and the acceptance criteria in `docs/TESTING.md`. Use real temporary files where filesystem or document integrity behavior requires them.

## Conversation handoffs

- When the user asks to "handoff" a conversation, write a concise but sufficient summary of the chat so far to `/sailhome/eugenef/md/agent_handoff.md`. Overwrite any previous contents. Include the current objective, relevant context and decisions, work completed, outstanding work, important file paths or references, and any constraints needed for another chat to continue. If the user specifies what to hand off, follow that scope and emphasis.
- When the user asks to "pickup" a conversation, read `/sailhome/eugenef/md/agent_handoff.md` and use its contents as context for the current chat. After successfully reading it, clear the file's contents, leaving the file in place for a future handoff. Then continue from the handoff and the user's current request.
- Treat the handoff file as temporary, single-use context between chats. Do not write a handoff or clear the file unless the user asks for the corresponding action.
