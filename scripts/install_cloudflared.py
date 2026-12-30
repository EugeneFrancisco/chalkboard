#!/usr/bin/env python3
"""Install the official optional tunnel client under this repo's ignored .tools/."""
from __future__ import annotations

import argparse
import io
import os
from pathlib import Path
import platform
import re
import subprocess
import tarfile
import tempfile
import urllib.request

MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024


def asset_name(system, machine):
    arch = {'x86_64': 'amd64', 'amd64': 'amd64', 'aarch64': 'arm64', 'arm64': 'arm64',
            'i386': '386', 'i686': '386', 'x86': '386', 'armv7l': 'arm'}.get(machine.lower())
    system = system.lower()
    if not arch or system not in ('linux', 'darwin', 'windows'):
        raise ValueError(f'Unsupported platform: {system}/{machine}; install cloudflared manually.')
    if system == 'windows' and arch not in ('amd64', '386'):
        raise ValueError('Install an appropriate cloudflared Windows executable manually.')
    suffix = '.tgz' if system == 'darwin' else '.exe' if system == 'windows' else ''
    return f'cloudflared-{system}-{arch}{suffix}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', help='Release tag, e.g. 2026.12.2; defaults to latest official release')
    parser.add_argument('--force', action='store_true', help='Replace an existing local tunnel executable')
    args = parser.parse_args()
    if args.version and not re.fullmatch(r'\d{4}\.\d{1,2}\.\d+', args.version):
        parser.error('--version must be a release tag such as 2026.12.2')
    target = Path(__file__).resolve().parent.parent / '.tools' / ('cloudflared.exe' if os.name == 'nt' else 'cloudflared')
    if target.exists() and not args.force:
        print(f'Already installed: {target}. Use --force to replace it.')
        return 0
    temporary = None
    try:
        asset = asset_name(platform.system(), platform.machine())
        release = f'download/{args.version}' if args.version else 'latest/download'
        url = f'https://github.com/cloudflare/cloudflared/releases/{release}/{asset}'
        print(f'Downloading official Cloudflare release: {url}', flush=True)
        with urllib.request.urlopen(url, timeout=60) as response:
            body = response.read(MAX_DOWNLOAD_BYTES + 1)
        if len(body) > MAX_DOWNLOAD_BYTES:
            raise ValueError('Download exceeded the expected executable size limit.')
        if asset.endswith('.tgz'):
            with tarfile.open(fileobj=io.BytesIO(body), mode='r:gz') as archive:
                matches = [item for item in archive.getmembers() if Path(item.name).name == 'cloudflared' and item.isfile()]
                if len(matches) != 1 or matches[0].size > MAX_DOWNLOAD_BYTES:
                    raise ValueError('The release archive does not contain the expected executable.')
                # Read the one executable without extracting any archive paths.
                with archive.extractfile(matches[0]) as executable:
                    body = executable.read()
        target.parent.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.cloudflared-', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(body)
        temporary.chmod(0o755)
        os.replace(temporary, target)
        temporary = None
        subprocess.run([str(target), '--version'], check=True)
        print(f'Installed: {target}')
        return 0
    except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as exc:
        print(f'Installation failed: {exc}')
        return 1
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    raise SystemExit(main())
