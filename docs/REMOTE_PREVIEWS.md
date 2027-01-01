# Temporary remote previews

When the viewer runs on a machine reached over SSH, use a Cloudflare Quick Tunnel to open it directly from the local browser. The same command works for later boards and sessions; the public hostname and login token are generated fresh at startup.

## One-time setup

Install the optional official `cloudflared` executable. From this development repository:

```sh
python3 scripts/install_cloudflared.py
```

The installer selects Linux/macOS/Windows and CPU architecture, downloads from Cloudflare's official GitHub releases over HTTPS, and writes into the ignored `.tools/` directory. It leaves an existing executable alone unless `--force` is supplied. Use `--version 2026.12.2` to select the release used during initial validation. The binary is not committed or bundled with Chalkboard.

Alternatively, install `cloudflared` using your platform's package manager or [Cloudflare's official download instructions](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/). The executable lookup order is explicit `--cloudflared PATH`, `CLOUDFLARED_PATH`, system PATH, then this development repository's `.tools/` directory. For an installed Chalkboard package, prefer PATH or the environment variable.

## Start a Chalkboard preview

For a disposable test, run `python3 tests/workspace.py demo --tunnel` from the checkout. Replace `demo` with any [fixture name](../tests/README.md). Use the printed status and stop commands for that copy.

For an existing workspace and board, run

```sh
export PATH="/move/u/eugenef/chalkboard/bin:$PATH"
chalkboard -C /path/to/workspace view default --tunnel --background --no-browser
```

For a new board:

```sh
chalkboard -C /path/to/workspace new research --tunnel --background --no-browser
```

The working directory must have been initialized with `chalkboard init`. Copy the complete **Public** URL printed by the command into your browser. It includes the board name and a random login token. The token is exchanged for an HttpOnly, SameSite=Lax cookie and removed from the address bar; tunneled HTTPS sessions also set Secure.

With `--background`, the viewer and tunnel run in a detached process independent of the launching SSH terminal or agent tool session. The command returns once the preview is ready. Running the same background command again reuses the healthy preview and prints its current URL. Inspect or stop it with:

```sh
chalkboard -C /path/to/workspace preview status --board default --json
chalkboard -C /path/to/workspace preview stop --board default
```

Stopping the preview shuts down its viewer and Cloudflare child process. If the tunnel exits unexpectedly the viewer also stops; status will no longer report a working link. Run `view --tunnel --background` again to create a new preview. Machine reboot, process termination, or remote infrastructure failure can still end a preview; this is not a permanent hosting service.

Omit `--background` to run in the foreground, where Ctrl+C stops both processes. Keep that foreground command running. Rerun it after termination to obtain a new public link. Multiple boards can run at once. Each new viewer tries port 8743 and automatically uses a free port if it's busy. Its tunnel follows the assigned port without SSH forwarding. Use `--cloudflared /path/to/cloudflared` to select an executable. Starting a tunnel is incompatible with `new --no-open`.

Each invocation creates a temporary accountless Quick Tunnel with no persistent hostname. This is a development preview mechanism. A permanent remote option remains a separate design task. Cloudflare describes Quick Tunnel lifecycle and limits in its [Quick Tunnel documentation](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).

## Access boundaries

Share the complete login link only with the intended user. It permits workspace browsing, board edits, and [Markdown source writes](../chalkboard/AGENTS.md#source-previews-and-markdown-saves). The viewer has no per-user roles.

The origin server continues listening only on `127.0.0.1`. All API requests still require session authentication. The wrapper configures only the exact newly assigned public HTTPS origin and hostname; it does not allow all `trycloudflare.com` domains or trust client-supplied forwarded hosts. Cloudflare forwards the local Host header explicitly, and the viewer permits the configured public Origin so edits work through HTTPS. Connection metadata affects the cookie Secure flag only, not authentication.

Tokens and current public URLs never go into tracked files or saved board content. Background operation keeps a private runtime record and startup log in `.chalkboard/runtime/` (directory mode 0700, files 0600 on POSIX). These contain the current login link; treat them as credentials. A separate management secret authorizes local shutdown and never appears in the browser link or normal status output. Status checks the authenticated listener instead of trusting an old PID or URL. Graceful shutdown removes credentials from the runtime record; any retained log contains only an expired login token. Restarting the viewer creates a new token. The optional Cloudflare client runs as a child process with automatic updates disabled, bounded startup time, continuous log draining, and cleanup on failure/exit. It uses HTTP/2 transport and loopback-only metrics.

## Other local development servers

The same tunnel helper can expose another existing loopback server:

```sh
python3 scripts/tunnel.py 'http://localhost:3000/some/path?existing=value'
```

The helper preserves the original path/query/fragment in the printed public URL. It keeps running until Ctrl+C, then closes only its tunnel. The target application is responsible for its own authentication and any public-origin rules. For Chalkboard, use the integrated `view --tunnel` command so those rules are configured correctly. The generic helper cannot retrofit that configuration into an already running Chalkboard viewer.

## Browser login and temporary travel notes

An investigation on 2026-12-28 (UTC) found two general failures: the foreground viewer/tunnel had terminated (Cloudflare error 1033), and clicking a login link from another site could lose a `SameSite=Strict` cookie during the redirect. Detached previews address process lifetime; `SameSite=Lax` permits the top-level link navigation while API mutations retain authentication, JSON validation, and exact Origin checks. Secure and HttpOnly remain enabled for tunneled cookies. See [MDN's SameSite explanation](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie#samesitesamesite-value).

The owner was using Safari in China when reporting this. **No China-specific networking, DNS, proxy, provider, or security overrides have been added. There is currently no China-specific cleanup to perform on returning to the U.S.** Retain the background-process and browser-login fixes in the U.S. If the fresh link still cannot connect from China, obtain the exact browser/network error before changing routing. Record any future regional workaround here with its removal steps, and keep it opt-in.

## Troubleshooting

- `CLOUDFLARED_NOT_FOUND`: install the executable or specify it explicitly.
- `TUNNEL_TIMEOUT` / `TUNNEL_START_FAILED`: check the included diagnostic excerpt and outbound access to Cloudflare, then retry. Startup waits for both the public URL and a registered edge connection before printing the Public link.
- A newly created hostname may take a short time to resolve in DNS; wait briefly and refresh if the browser reports that the host cannot be found.
- Cloudflare error 1033 or an expired link: inspect `preview status`; restart the stopped preview and use its current Public link.
- `UNAUTHORIZED`: open the complete token-bearing Public link from the currently running command.
- `INVALID_ORIGIN`: use the integrated command; a manually attached tunnel lacks the viewer's configured public origin.
- If a requested port is already in use, omit `--port` or pass `--port 0` to choose a free port automatically.

## Verification

Offline tests cover tunnel executable lookup, safe arguments, readiness, failure/timeout cleanup, CLI options, exact origin/hostname validation, authentication, and cookies. The initial live Cloudflare smoke check opens the generated public URL in Chromium and checks both rendering and an authenticated no-op save. No live Cloudflare connection is needed for normal test runs.
