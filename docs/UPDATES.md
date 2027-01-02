# Updating Chalkboard and preparing a release

Update the application once per installation. Bring each workspace up to date when someone uses it. An installer should never search the user's disk for projects. A repository owner does not need to commit a runtime or coordinate a Git change to deliver a new renderer.

## Current development workflow

The editable installation loads Python and web assets from the checkout. The installed command is `chalkboard`. A developer can name a local symlink to that executable `chalkboard-dev` to reserve `chalkboard` for a future release. This changes only how the shell finds the executable.

Save edits and stop old viewers before pulling code or switching branches. Use Ctrl+C in the foreground, or run `chalkboard-dev preview stop --board research` for a managed viewer. A background launch can reuse an existing process. Reloading the browser alone leaves the old Python process running.

For an editable checkout at `~/chalkboard` with that symlink, run these commands from an existing project that has a board named `research`. Substitute `chalkboard` if using the standard entry point.

```sh
git -C ~/chalkboard pull --ff-only
chalkboard-dev view research
```

If dependencies, entry points, or packaging changed, rerun `~/chalkboard/.venv/bin/python -m pip install -e ~/chalkboard` after pulling and before launching. Pull updates the checked-out branch. Confirm the branch and commit when reproducing a development issue because several commits can report the same application version.

### Dependencies in an older development install

After pulling NumPy support into an older editable checkout, repeat the editable install to add NumPy 1.24 or later. If an array or photo library is missing, check which Python runs the launcher. Your shell’s `pip3` may use a different environment.

```sh
head -n 1 "$(command -v chalkboard-dev)"
```

For a first line of `#!/Users/you/chalkboard/.venv/bin/python`, run the following commands. If the path differs, use the Python executable shown after `#!`.

```sh
~/chalkboard/.venv/bin/python -m pip install -e ~/chalkboard
~/chalkboard/.venv/bin/python -c 'import numpy, PIL.Image, pillow_heif'
chalkboard-dev --version
```

Restart the viewer after installing. Verify a `.npy` table and a named array from a `.npz` archive in the installed viewer. Older collapsed cards can be expanded in place. Without Pillow, new images use fallback dimensions. HEIC and HEIF previews require both Pillow and pillow-heif.

## User-level skills

Run [`chalkboard setup`](../README.md#agent-commands) once per user when upgrading from the older skill that searched projects for `.chalkboard/AGENTS.md`. The new [skill](../chalkboard/SKILL.md) reads the [client guide](../chalkboard/AGENTS.md) via `chalkboard guide`. Pulling an editable checkout or upgrading a package updates the guide for all workspaces on the next invocation. With multiple installations, use the same executable for the guide and board operations, for example `chalkboard-dev guide`.

Rerun setup if the skill itself or the supported agent list changes. Workspace maintenance never writes to agent profiles. Legacy guides under `.chalkboard/` (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and `.github/copilot-instructions.md`) stay untouched because they may contain local edits. Update any project-specific references to run `chalkboard guide`.

## Workspace behavior today

| Operation | Effect |
| --- | --- |
| First `init` | Creates the workspace, with no default board. |
| Repeated `init`, or `view` and `new` in an initialized workspace | Runs the same maintenance before opening or creating a board. No second `init` is needed for normal viewer use. |
| Agent or CLI use without a viewer | Run `chalkboard init --json` if a storage upgrade is required. Version 1 is readable, but edits require an upgrade. |
| Reopening after a new preview ships | Eligible existing cards gain **Expand**. They stay collapsed and keep their layout until the user expands them. |

Maintenance creates `.chalkboard/.gitignore` containing `*` if absent. Existing ignore rules and tracked files stay as they are. Keep the SQLite database, history, backups and runtime credentials local. Git ignore rules do not protect already tracked files or prevent forced adds.

**Upgrade a version 1 workspace in its original location before moving it.** The upgrade saves a SQLite backup at `.chalkboard/state-v1-*.sqlite3` and converts internal file and folder references in every board, undo stack and redo stack. Version 2 resolves these paths against the current workspace and keeps external targets absolute. Clients still receive absolute paths. Moving the whole project, including its hidden workspace, preserves these references. A database backup cannot restore edits to source files.

**Before moving individual files**, run `init` or open the workspace with the updated application while sources are present. Version 2 gains optional identity and previous-path tables. On macOS the updated viewer or `init` also records local file bookmarks for existing sources, including those referenced only in history. Maintenance records identities for existing references and assigns source IDs to older linked CSV graphs, including history. Layout and revisions stay intact. Older builds read paths from their original snapshots and cannot follow subsequent moves. Files already missing before their first identity check need to be restored at the last known path or added again.

If a previously tracked file turned into a missing node after moving to a path used by an older node, leave it at the destination. Open the existing board with the updated viewer. The first read adds support for multiple source IDs at a reused path and retries the lookup using the saved identity.

**Older installations cannot open version 2.** Today both command names use the same `.chalkboard/` in a given directory. A different port only separates listeners. Until workspace isolation exists, test incompatible builds in disposable project copies. Include the files needed for the test and check for external references before editing sources.

## Rules for implementing updates

| Change | Implementation and verification |
| --- | --- |
| UI, rendering or backward-compatible settings | Ship code and assets with the application. Supply defaults for absent fields in saved nodes and history. Verify opening an old board leaves its revision and layout intact. |
| New file support | Extend `preview_kind` and the associated preview and rendering code. Keep new cards, old cards, the picker, HTTP metadata and the CLI consistent. Use `expandable` from current capabilities. Test a formerly unsupported card, expansion, undo and redo without re-adding it. Recognition alone does not implement a renderer. |
| CLI, HTTP or agent behavior | Update the packaged client guide with runnable calls and errors. Verify the installed `chalkboard guide` output. Keep development plans in repository docs. |
| Incompatible persisted data | Advance the storage version independently of the application version. Add an explicit upgrade for each supported predecessor. Back up under a write lock, convert state and both history stacks transactionally, preserve IDs and revisions, and reject unknown versions. Test interruption, retry, missing sources and reopening. |

The current upgrade handles **1 → 2**. A future version must extend the version checks and migration logic in [store.py](../chalkboard/store.py). Simply incrementing `SCHEMA_VERSION` would reject existing version 2 workspaces. Check [CLI startup](../chalkboard/cli.py), [managed previews](../chalkboard/preview.py) and [acceptance criteria](TESTING.md#lifecycle-recovery-and-agent-parity) together.

## First packaged release checklist

These are outstanding tasks for a stable distribution. The editable development install works independently of them.

- [ ] **Choose distribution and versioning.** Build a tested, tagged package with the `chalkboard` command. Set the release version in `chalkboard.__version__`, which supplies both package metadata and `chalkboard --version`. Select a package manager and publish verified install, upgrade, uninstall and recovery instructions. A Python wheel installed with pipx is a candidate. Users should be able to upgrade without a Git checkout.
- [ ] **Resolve development and release coexistence.** Decide how to select independent workspace storage before recommending both builds in one project. The proposed `chalkboard-dev` launcher would use `.chalkboard-dev/` and the release would use `.chalkboard/`. Test independent ignore rules, board history, backups, preview credentials, ports and shutdown. Exclude both private directories from browsing and source editing. Verify opening a dev board cannot migrate release state. Source edits still affect shared files.
- [ ] **Test the package outside the checkout.** On clean macOS and Linux installations, exercise the installed CLI, `chalkboard guide`, browser startup, bundled icons, fonts, scripts, workers and vendor assets. Run `chalkboard setup` in a disposable profile and verify [skill discovery](TESTING.md#lifecycle-recovery-and-agent-parity) in both clients. Check third-party notices. Exercise optional tunnel setup separately. Current [CI](../.github/workflows/tests.yml) installs the package and checks its version. Add an installed viewer smoke test and validate Safari and trackpad behavior on a Mac.
- [ ] **Prove safe upgrades and recovery.** Test an upgrade from a prior installation on disposable multi-board projects. Cover an already running older viewer, unavailable backup space, interrupted migration, a newer unsupported schema and restoration from a known good backup. Document how to stop all writers, preserve current state and restore with a compatible application. Reinstalling an older executable alone cannot undo a storage upgrade.
- [ ] **Publish release notes.** State supported platforms, application and storage versions, required upgrade sequence, compatibility limits, data location and known issues. Verify the documented commands from a fresh terminal.

## Later options

A dedicated `chalkboard update` wrapper, migration inspection commands and a portable board exchange format are proposals. Prefer the package manager for application updates first. If portable sharing is added, export selected board content with relative references and a format version. Omit local history, credentials, external machine paths and referenced file contents. Current [preview links](REMOTE_PREVIEWS.md#access-boundaries) grant live workspace access including edits. Read-only access and per-user roles remain future work.
