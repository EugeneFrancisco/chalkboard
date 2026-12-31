"""Standalone SVG snapshots (fit to all node bounds)."""
from __future__ import annotations

import base64
from html import escape as html_escape
from pathlib import Path
import re
import textwrap
from . import arrows


def escape(text):
    clean = re.sub(r"[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]", "", str(text))
    return html_escape(clean)


def _fit_label(lines, font, width, height):
    """Approximate browser wrapping without requiring installed font metrics."""
    def wrap(size):
        columns = max(1, int(width / (.55 * size)))
        wrapper = textwrap.TextWrapper(width=columns, break_on_hyphens=False)
        return [row for line in lines for row in (wrapper.wrap(line) or [''])]

    rows = wrap(font)
    if len(rows) * font * 1.28 <= height:
        return rows, font
    low, high = 1, int(font)
    while low < high:
        size = (low + high + 1) // 2
        if len(wrap(size)) * size * 1.28 <= height:
            low = size
        else:
            high = size - 1
    return wrap(low), low


def render_svg(board):
    from .images import IMAGE_LIMIT, browser_image
    from .server import preview_bytes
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
    if any(n.get('font_family') == 'Excalifont' and n.get('text') for n in nodes):
        face = Path(__file__).parent / 'web' / 'vendor' / 'Excalifont-Regular.woff2'
        encoded = base64.b64encode(face.read_bytes()).decode('ascii')
        parts.append('<style>@font-face{font-family:Excalifont;'
                     f'src:url(data:font/woff2;base64,{encoded}) format("woff2")}}</style>')
    for index, n in enumerate(nodes):
        if n["type"] == "arrow":
            parts.append(arrows.svg(n))
            continue
        nx, ny, w, h = n['x'] * 24, n['y'] * 24, n['width'] * 24, n['height'] * 24
        if n["type"] == "stroke":
            points = " ".join(f"{nx + u*w},{ny + v*h}" for u, v in n["points"])
            parts.append(f'<polyline points="{points}" fill="none" stroke="black" stroke-width="2" '
                         'stroke-linecap="round" stroke-linejoin="round"/>')
            continue
        color = escape(n.get('font_color', n.get('color', '#242424')))
        border = escape(n.get('border_color', n.get('color', '#242424') if n['type'] == 'shape' else 'transparent'))
        fill = escape(n.get('fill', 'white'))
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
                if path.stat().st_size <= IMAGE_LIMIT:
                    raw = preview_bytes(path, IMAGE_LIMIT)
                    if len(raw) > IMAGE_LIMIT:
                        raise ChalkboardError('SOURCE_TOO_LARGE', 'Image snapshot is limited to 32 MB.')
                    raw, mime = browser_image(path, raw)
                    data = base64.b64encode(raw).decode('ascii')
                    parts.append(f'<image width="{w}" height="{h}" preserveAspectRatio="xMidYMid meet" xlink:href="data:{mime};base64,{data}"/>')
            except (OSError, ValueError):
                label = source.get('name', 'Missing image')
        elif n['type'] in ('shape', 'text'):
            shape = n.get('shape', 'rectangle')
            if n.get('fill_style') == 'striped':
                parts.append(f'<defs><pattern id="stripes{index}" patternUnits="userSpaceOnUse" '
                             f'width="8" height="8" patternTransform="rotate(45)">'
                             f'<rect x="3" width="2" height="8" fill="{fill}"/></pattern></defs>')
                fill = f'url(#stripes{index})'
            outline = f'fill="{fill}" stroke="{border}" stroke-width="{stroke_width}"'
            if n.get('border_style') == 'dashed':
                outline += f' stroke-dasharray="{4*stroke_width} {3*stroke_width}"'
            elif n.get('border_style') == 'dotted':
                outline += f' stroke-dasharray="0 {3*stroke_width}" stroke-linecap="round"'
            inset = min(stroke_width / 2, w / 4, h / 4)
            if shape == 'ellipse':
                parts.append(f'<ellipse cx="{w/2}" cy="{h/2}" rx="{w/2-inset}" ry="{h/2-inset}" {outline}/>')
            elif shape == 'diamond':
                parts.append(f'<polygon points="{w/2},{inset} {w-inset},{h/2} {w/2},{h-inset} {inset},{h/2}" stroke-linejoin="round" {outline}/>')
            else:
                radius = min(w, h) * .15 if n.get('rounded') else 0
                parts.append(f'<rect x="{inset}" y="{inset}" width="{w-2*inset}" height="{h-2*inset}" rx="{radius}" {outline}/>')
        elif n['type'] == 'graph':
            parts.append(f'<rect width="{w}" height="{h}" rx="8" fill="white" stroke="#dde5e6"/>')
            label = n['graph'].get('title') or n['graph']['kind']
        elif n['type'] in ('file', 'pdf', 'powerpoint', 'tensorboard', 'wandb'):
            parts.append(f'<rect width="{w}" height="{h}" rx="4" fill="#fafafa" stroke="#ddd"/>')
            label = source.get('name', 'File')
            if tags := n.get('metrics', {}).get('tags'):
                label += '\n' + ', '.join(tags)
            if n['type'] == 'pdf':
                label += f" · p. {n['page']}"
            elif n['type'] == 'powerpoint':
                label += f" · slide {n['slide']}"
        font = n.get('font_size', 24)
        family = escape(n.get('font_family', 'Helvetica, Arial, sans-serif'))
        lines = label.splitlines()
        pad_x = pad_y = 8
        if lines and n['type'] in ('shape', 'text'):
            fraction = {'ellipse': .16, 'diamond': .25}.get(n.get('shape'))
            if fraction:
                pad_x, pad_y = w * fraction, h * fraction
            else:
                pad_x = pad_y = stroke_width + 3
            if not n.get('auto_size'):
                lines, font = _fit_label(lines, font, w - 2 * pad_x, h - 2 * pad_y)
        horizontal = n.get('horizontal_align', 'center' if n['type'] == 'shape' else 'left')
        vertical = n.get('vertical_align', 'middle' if n['type'] == 'shape' else 'top')
        text_x = w / 2 if horizontal == 'center' else w - pad_x if horizontal == 'right' else pad_x
        anchor = {'left': 'start', 'center': 'middle', 'right': 'end'}[horizontal]
        total_height = len(lines) * font * 1.28
        text_y = (h - total_height) / 2 + font if vertical == 'middle' else h - pad_y - total_height + font if vertical == 'bottom' else font + pad_y
        style = ''
        if n.get('bold'):
            style += ' font-weight="bold"'
        if n.get('italic'):
            style += ' font-style="italic"'
        decorations = [mark for key, mark in [('underline', 'underline'), ('strikethrough', 'line-through')] if n.get(key)]
        if decorations:
            style += f' text-decoration="{" ".join(decorations)}"'
        for line_index, line in enumerate(lines):
            parts.append(f'<text x="{text_x}" y="{text_y + line_index * font * 1.28}" text-anchor="{anchor}" font-family="{family}" font-size="{font}" fill="{color}"{style}>{escape(line)}</text>')
        parts.append('</g></g>')
    parts.append('</svg>')
    return '\n'.join(parts) + '\n'
