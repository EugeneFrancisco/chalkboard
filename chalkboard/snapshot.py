"""Dependency-free standalone SVG snapshots (fit to all node bounds)."""
from __future__ import annotations

import base64
from html import escape as html_escape
from pathlib import Path
import re


def escape(text, quote=True):
    clean = re.sub(r"[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]", "", str(text))
    return html_escape(clean, quote=quote)


def render_svg(board):
    from .server import IMAGE_TYPES, preview_bytes
    from .store import ChalkboardError
    nodes = board['nodes']
    if any(n.get('crop') for n in nodes):
        raise ChalkboardError('UNSUPPORTED_SNAPSHOT', 'SVG export of cropped images is not supported yet; use a structural JSON snapshot.')
    if nodes:
        left = min(n['x'] for n in nodes) - 2
        top = min(n['y'] for n in nodes) - 2
        right = max(n['x'] + n['width'] for n in nodes) + 2
        bottom = max(n['y'] + n['height'] for n in nodes) + 2
    else:
        left, top, right, bottom = -20, -15, 20, 15
    # SVG screen dimensions use CSS pixels; state always uses lattice units.
    x, y, width, height = left * 24, top * 24, (right - left) * 24, (bottom - top) * 24
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="{x} {y} {width} {height}" width="{min(4096, width)}" height="{min(4096, height)}">',
             f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="white"/>',
             f'<title>{escape(board["name"])} — revision {board["revision"]}</title>']
    for index, n in enumerate(nodes):
        nx, ny, w, h = n['x'] * 24, n['y'] * 24, n['width'] * 24, n['height'] * 24
        color = escape(n.get('font_color', n.get('color', '#242424')), quote=True)
        border = escape(n.get('border_color', n.get('color', '#242424') if n['type'] == 'shape' else 'transparent'), quote=True)
        fill = escape(n.get('fill', 'white'), quote=True)
        stroke_width = n.get('stroke_width', 2)
        source = n.get('source', {})
        missing = source and not source.get('exists', True)
        parts.append(f'<g transform="translate({nx} {ny})">')
        parts.append(f'<clipPath id="clip{index}"><rect width="{w}" height="{h}"/></clipPath><g clip-path="url(#clip{index})">')
        label = n.get('text', '')
        if n.get('collapsed') or missing:
            parts.append(f'<rect width="{w}" height="{h}" rx="6" fill="#f1f1f0" stroke="#ddd"/>')
            label = (source.get('name', 'File') + ' can’t be found.') if missing else source.get('name', 'File')
        elif n['type'] == 'image':
            path = Path(source['path'])
            try:
                if path.stat().st_size <= 32 * 1024 * 1024:
                    raw = preview_bytes(path, 32 * 1024 * 1024)
                    if len(raw) > 32 * 1024 * 1024:
                        raise ChalkboardError('SOURCE_TOO_LARGE', 'Image snapshot is limited to 32 MB.')
                    data = base64.b64encode(raw).decode('ascii')
                    mime = IMAGE_TYPES.get(path.suffix.lower(), 'image/png')
                    parts.append(f'<image width="{w}" height="{h}" preserveAspectRatio="xMidYMid meet" xlink:href="data:{mime};base64,{data}"/>')
            except OSError:
                label = source.get('name', 'Missing image')
        elif n['type'] == 'shape':
            shape = n.get('shape', 'rectangle')
            if shape == 'ellipse':
                parts.append(f'<ellipse cx="{w/2}" cy="{h/2}" rx="{max(0,w/2-1)}" ry="{max(0,h/2-1)}" fill="{fill}" stroke="{border}" stroke-width="{stroke_width}"/>')
            elif shape == 'diamond':
                parts.append(f'<polygon points="{w/2},1 {w-1},{h/2} {w/2},{h-1} 1,{h/2}" fill="{fill}" stroke="{border}" stroke-width="{stroke_width}"/>')
            else:
                parts.append(f'<rect x="1" y="1" width="{max(0,w-2)}" height="{max(0,h-2)}" fill="{fill}" stroke="{border}" stroke-width="{stroke_width}"/>')
        elif n['type'] == 'text':
            parts.append(f'<rect x="1" y="1" width="{max(0,w-2)}" height="{max(0,h-2)}" fill="{fill}" stroke="{border}" stroke-width="{stroke_width}"/>')
        elif n['type'] == 'graph':
            parts.append(f'<rect width="{w}" height="{h}" rx="8" fill="white" stroke="#dde5e6"/>')
            label = n['graph'].get('title') or n['graph']['kind']
        elif n['type'] in ('file', 'pdf'):
            parts.append(f'<rect width="{w}" height="{h}" rx="4" fill="#fafafa" stroke="#ddd"/>')
            label = source.get('name', 'File')
            if n['type'] == 'pdf':
                label += f" · p. {n['page']}"
        font = n.get('font_size', 24)
        family = escape(n.get('font_family', 'Helvetica, Arial, sans-serif'), quote=True)
        lines = label.splitlines()
        horizontal = n.get('horizontal_align', 'center' if n['type'] == 'shape' else 'left')
        vertical = n.get('vertical_align', 'middle' if n['type'] == 'shape' else 'top')
        text_x = w / 2 if horizontal == 'center' else w - 8 if horizontal == 'right' else 8
        anchor = {'left': 'start', 'center': 'middle', 'right': 'end'}[horizontal]
        total_height = len(lines) * font * 1.28
        text_y = (h - total_height) / 2 + font if vertical == 'middle' else h - 8 - total_height + font if vertical == 'bottom' else font + 8
        for line_index, line in enumerate(lines):
            parts.append(f'<text x="{text_x}" y="{text_y + line_index * font * 1.28}" text-anchor="{anchor}" font-family="{family}" font-size="{font}" fill="{color}">{escape(line)}</text>')
        parts.append('</g></g>')
    parts.append('</svg>')
    return '\n'.join(parts) + '\n'
