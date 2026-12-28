#!/usr/bin/env python3
"""Expose any loopback dev URL through a temporary Cloudflare link.

For Chalkboard, prefer `chalkboard view NAME --tunnel --no-browser`, which
also configures the allowed public Origin for edits.
"""
import argparse
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit, urlunsplit
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from chalkboard.store import ChalkboardError
from chalkboard.tunnel import QuickTunnel


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url', help='Existing local URL; its path and query are preserved')
    parser.add_argument('--cloudflared', help='Path to cloudflared')
    args = parser.parse_args()
    connector = None
    try:
        connector = QuickTunnel(args.url, binary=args.cloudflared)
        origin = connector.start()
        source, public = urlsplit(args.url), urlsplit(origin)
        print(urlunsplit((public.scheme, public.netloc, source.path or '/', source.query, source.fragment)), flush=True)
        print('Keep this process running. Ctrl+C closes the tunnel.', flush=True)
        while connector.process.poll() is None:
            time.sleep(.5)
        raise ChalkboardError('TUNNEL_CLOSED', 'Cloudflare tunnel exited; rerun for a new URL.')
    except KeyboardInterrupt:
        return 0
    except (ChalkboardError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        if connector:
            connector.stop()


if __name__ == '__main__':
    raise SystemExit(main())
