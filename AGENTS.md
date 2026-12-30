# Agent guide

## Repository and product boundary

This directory is the broad **Chalkboard development repository**. Product source, development tooling, documentation, and tests belong here. The installation supplies executable code and web assets. Each **`.chalkboard/` directory inside a user's working directory** holds local workspace state and generated guides. Never put this repository inside a generated workspace. Read [the update strategy and release checklist](docs/UPDATES.md) before changing packaging, initialization, storage compatibility, or file recognition.

A working Python/browser prototype now exists. Read [README.md](README.md) for setup and remote viewing and [docs/PROTOTYPE.md](docs/PROTOTYPE.md) for implemented scope and decisions. The remaining design documents describe the broader product target; do not assume all specified features are implemented.

The `prototype/word-excel` branch is for Office views and editing experiments. Flag unrelated requests before changing files so the work can continue on `main` or another appropriate branch.

## Where to read

All agents should start with [docs/DESIGN.md](docs/DESIGN.md), then read only the documents relevant to their work. Check [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md) before resolving an ambiguity.

| Agent or task | Primary documents | Additional documents when needed |
| --- | --- | --- |
| Coding: canvas, selection, gestures, undo | [INTERACTIONS.md](docs/INTERACTIONS.md) | [VISUAL_DESIGN.md](docs/VISUAL_DESIGN.md), [NODE_TYPES.md](docs/NODE_TYPES.md) |
| Coding: renderers and editors | [NODE_TYPES.md](docs/NODE_TYPES.md) | [INTERACTIONS.md](docs/INTERACTIONS.md), [ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Coding: remote preview and tunnels | [REMOTE_PREVIEWS.md](docs/REMOTE_PREVIEWS.md) | [PROTOTYPE.md](docs/PROTOTYPE.md), [ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Coding: CLI, server, persistence, filesystem | [ARCHITECTURE.md](docs/ARCHITECTURE.md) | [Client guide](chalkboard/AGENTS.md) |
| Coding: agent tools and integrations | [Client guide](chalkboard/AGENTS.md) | [ARCHITECTURE.md](docs/ARCHITECTURE.md), [INTERACTIONS.md](docs/INTERACTIONS.md) |
| Coding: UI and styling | [VISUAL_DESIGN.md](docs/VISUAL_DESIGN.md) | [INTERACTIONS.md](docs/INTERACTIONS.md), [NODE_TYPES.md](docs/NODE_TYPES.md) |
| Testing agents | [TESTING.md](docs/TESTING.md) | The domain document for the feature under test; [OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md) for unresolved expectations |
| Planning and design agents | [OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md) | The affected domain documents |

## Opening the agent testing harness

When asked to open the [agent integration harness](tests/README.md#interactive-agent-harness), include an authenticated Cloudflare link by default unless the user requests local-only access. Run this from the checkout root in a persistent background session and leave it running.

```sh
python3 tests/agent_harness/serve.py --port 0 --tunnel
```

Wait for the harness to verify the tunnel and print its HTTPS login URL. Confirm the requested fixture appears as `Ready` in the authenticated `/status` response. The humanoid tab is `humanoid-walking`. Each launch creates fresh disposable copies, so reuse a live session for follow-ups when possible.

Give the user the complete clickable HTTPS login URL, including its token. Keep it private because anyone with the link can run prompts on the user's account. Keep logs private and outside the checkout. If Cloudflare fails, follow [preview troubleshooting](docs/REMOTE_PREVIEWS.md#troubleshooting) and provide SSH forwarding as a fallback.

## Quick Chalkboards in fake directories

When the user asks for a Chalkboard in a fake directory, test desktop, or fixture, use [tests/fixtures/](tests/fixtures/). Run `python3 tests/workspace.py` from the checkout root to list templates. Use the requested template, choose one matching the feature from [the test guide](tests/README.md), or default to `demo` for a mixed desktop.

```sh
python3 tests/workspace.py demo --tunnel
```

Replace `demo` with the chosen name. This creates a fresh copy using the current checkout, initializes a blank `default` board, and starts the local viewer with a background Cloudflare tunnel. Leave the board blank unless the user requests content. Never initialize or edit a template in place. If cloudflared is missing, run `python3 scripts/install_cloudflared.py` and retry.

Run the printed status command and give the user the complete, clickable `public_url` including its login token, along with the workspace path. Leave the preview running for them. If the link fails to resolve, follow [remote preview troubleshooting](docs/REMOTE_PREVIEWS.md#troubleshooting) and report any remaining connection issue. For follow-ups on the same session, use the printed workspace path and status or stop command. Each new helper invocation creates a separate copy.

## Remote previews over SSH

When the user needs to open a server running on this SSH host, prefer an authenticated Cloudflare preview and give the complete public login URL. Use `chalkboard view NAME --tunnel --background --no-browser` so the preview survives the launching tool/terminal; retrieve its live link with `chalkboard preview status --board NAME`; follow [docs/REMOTE_PREVIEWS.md](docs/REMOTE_PREVIEWS.md) for setup and lifecycle. Public URLs expire/change, so always use the current command output instead of saving a hostname in docs. Use `python3 scripts/tunnel.py LOCAL_URL` for other local development servers with their own origin/authentication rules. Keep token values and current URLs out of tracked files. Permanent remote deployment remains separate. No China-specific overrides are currently installed; document any future travel workaround and its removal steps in the remote preview guide.

## Design priority: first-class agent APIs

For every new feature or change to how users interact with Chalkboard, including prototypes, **consider how an agent using the installed product can perform the same task through harness tool calls**. For example, when adding a node type or editor, cover how agents create the node, inspect its state, and apply edits.

Expose board edits as documented, first-class API commands through the same command path the UI uses. Agents must be able to discover and perform these edits without searching Chalkboard's source code or directly modifying checkpoints, databases, or state files. Include a runnable tool-call example in the client guide. If a prototype leaves a capability UI-only, record the gap and proposed command in the affected docs.

The installed client guide is maintained in [chalkboard/AGENTS.md](chalkboard/AGENTS.md), packaged with the application, and exported directly to `.chalkboard/AGENTS.md` by `chalkboard init`. Re-running initialization refreshes that copy. **Update this guide whenever an API call is added or its client-visible behavior changes.** Keep its contents limited to information that must be exposed to a front-end client or agent using Chalkboard, including supported calls, required arguments, results, errors, and relevant board/source semantics. Every addition must help a client understand or use the released interface. Keep development instructions, internal implementation details, design proposals, and other unnecessary information in this repository's development docs.

Initialization also exports `.chalkboard/CLAUDE.md`, `.chalkboard/GEMINI.md`, and `.chalkboard/.github/copilot-instructions.md` as short entry files referencing the shared client guide. Maintain the API documentation in `chalkboard/AGENTS.md` so every agent receives the same contract. Keep these exports inside `.chalkboard/`. Document explicit loading from the workspace root because client discovery rules vary.

## Working rules

- Preserve the distinction between source files, file references, node instances, and chalkboard-owned content.
- Source file data stays in the source file. `.chalkboard/` must not become a duplicate store of referenced file contents. Board-owned text and shapes may be stored there.
- Moving, resizing, cropping, collapsing, grouping, or removing a node is a board operation. Removing a node must never delete its source file.
- Single click selects in board focus. Double click enters node focus/edit mode where supported. Selection and focus are different states.
- Use **window resizing** for changing a node's viewport and **scaling** for changing content size with the node. Images scale proportionally. Other nodes use window resizing.
- Keep macOS and Linux compatibility, responsive interactions, and file integrity central to implementation choices.
- Visible UI text must add useful information. Avoid redundant instructions such as “Drag to select an area” beside crop controls; see docs/VISUAL_DESIGN.md. Prefer the visual interaction itself and accessible icon names.
- Requirements are documented separately from proposals. Do not present unimplemented commands or proposed schemas as working features. Record consequential decisions and update the affected docs when they are settled.
- Testing agents should use isolated fake directories and the acceptance criteria in `docs/TESTING.md`. Use real temporary files where filesystem or document integrity behavior requires them.

## Conversation handoffs

- When the user asks to "handoff" a conversation, write a concise but sufficient summary of the chat so far to `/sailhome/eugenef/md/agent_handoff.md`. Overwrite any previous contents. Include the current objective, relevant context and decisions, work completed, outstanding work, important file paths or references, and any constraints needed for another chat to continue. If the user specifies what to hand off, follow that scope and emphasis.
- When the user asks to "pickup" a conversation, read `/sailhome/eugenef/md/agent_handoff.md` and use its contents as context for the current chat. After successfully reading it, clear the file's contents, leaving the file in place for a future handoff. Then continue from the handoff and the user's current request.
- Treat the handoff file as temporary, single-use context between chats. Do not write a handoff or clear the file unless the user asks for the corresponding action.
