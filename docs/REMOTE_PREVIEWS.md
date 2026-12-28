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

```sh
export PATH="/move/u/eugenef/chalkboard/bin:$PATH"
chalkboard -C /tmp/chalkboard-demo view demo --tunnel --no-browser
```

For a new board:

```sh
chalkboard -C /path/to/workspace new research --tunnel --no-browser
```

The working directory must have been initialized with `chalkboard init`. Copy the complete **Public** URL printed by the command into your browser. It includes the board name and a random login token. The token is exchanged for an HttpOnly, SameSite=Strict cookie and removed from the address bar; tunneled HTTPS sessions also set Secure.

The viewer and tunnel share one foreground command. Keep it running; Ctrl+C stops both. If the tunnel exits unexpectedly the viewer stops serving, with an explanation. Rerun the command to obtain a new public link. A free port can be chosen with `--port 8744` or `--port 0`; no SSH forwarding is required. Use `--cloudflared /path/to/cloudflared` to select an executable. Starting a tunnel is incompatible with `new --no-open`.

Each invocation creates a temporary accountless Quick Tunnel with no persistent hostname. This is a development preview mechanism. A permanent remote option remains a separate design task. Cloudflare describes Quick Tunnel lifecycle and limits in its [Quick Tunnel documentation](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).

## Access boundaries

The full token-bearing URL grants the holder viewer access, including browsing readable files on the server, explicitly adding file references, and changing board presentation. Share it only with intended users. Source content remains read-only in this prototype. There is no user identity or sharing-role model yet.

The origin server continues listening only on `127.0.0.1`. All API requests still require session authentication. The wrapper configures only the exact newly assigned public HTTPS origin and hostname; it does not allow all `trycloudflare.com` domains or trust client-supplied forwarded hosts. Cloudflare forwards the local Host header explicitly, and the viewer permits the configured public Origin so edits work through HTTPS. Connection metadata affects the cookie Secure flag only, not authentication.

Tokens and current public URLs are printed at startup, not written into tracked files or saved board state. Restarting the viewer creates a new token. The optional Cloudflare client runs as a child process with automatic updates disabled, bounded startup time, continuous log draining, and cleanup on failure/exit. It uses HTTP/2 transport and loopback-only metrics.

## Other local development servers

The same tunnel helper can expose another existing loopback server:

```sh
python3 scripts/tunnel.py 'http://localhost:3000/some/path?existing=value'
```

The helper preserves the original path/query/fragment in the printed public URL. It keeps running until Ctrl+C, then closes only its tunnel. The target application is responsible for its own authentication and any public-origin rules. For Chalkboard, use the integrated `view --tunnel` command so those rules are configured correctly. The generic helper cannot retrofit that configuration into an already running Chalkboard viewer.

## Troubleshooting

- `CLOUDFLARED_NOT_FOUND`: install the executable or specify it explicitly.
- `TUNNEL_TIMEOUT` / `TUNNEL_START_FAILED`: check the included diagnostic excerpt and outbound access to Cloudflare, then retry. Startup waits for both the public URL and a registered edge connection before printing the Public link.
- A newly created hostname may take a short time to resolve in DNS; wait briefly and refresh if the browser reports that the host cannot be found.
- An expired link or Cloudflare connection error: rerun the command and use its new Public link.
- `UNAUTHORIZED`: open the complete token-bearing Public link from the currently running command.
- `INVALID_ORIGIN`: use the integrated command; a manually attached tunnel lacks the viewer's configured public origin.
- Port already in use: stop the older viewer or supply another `--port`.

## Verification

Offline tests cover tunnel executable lookup, safe arguments, readiness, failure/timeout cleanup, CLI options, exact origin/hostname validation, authentication, and cookies. The initial live Cloudflare smoke check opens the generated public URL in Chromium and checks both rendering and an authenticated no-op save. No live Cloudflare connection is needed for normal test runs.
