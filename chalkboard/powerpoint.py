"""Read one slide in presentation order. Only follow internal package links."""
from base64 import b64encode
import posixpath
import re
from xml.etree import ElementTree as ET

from .office import MAX_TABLE_COLUMNS, MAX_TABLE_ROWS, OfficePreviewError, read_xml


EMU_PER_POINT = 12700
MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_ELEMENTS = 1000
MAX_PARAGRAPHS = 2000
MAX_RUNS = 10000
EMPTY = ET.Element('empty')


def _xml(package, path):
    root, _ = read_xml(package, path)
    # DrawingML and PresentationML share local names across OOXML editions.
    for element in root.iter():
        element.tag = element.tag.rpartition('}')[2]
    return root


def _reference(element, name='id'):
    return next((value for key, value in element.items() if key.endswith('}' + name)), None)


class _Part:
    def __init__(self, package, path):
        self.root = _xml(package, path) if path else EMPTY
        self.links = {}
        if not path:
            return
        folder, filename = posixpath.split(path)
        rels = posixpath.join(folder, '_rels', filename + '.rels')
        if rels not in package.namelist():
            return
        for rel in _xml(package, rels):
            if rel.get('TargetMode', 'Internal') != 'Internal' or not rel.get('Target'):
                continue
            target = posixpath.normpath(posixpath.join(folder, rel.get('Target'))).lstrip('/')
            if target.startswith('ppt/') and rel.get('Id'):
                kind = rel.get('Type', '').rpartition('/')[2]
                self.links.setdefault(kind, {})[rel.get('Id')] = target

    def related(self, kind):
        return next(iter(self.links.get(kind, {}).values()), None)


def _number(element, key, default=0):
    value = element.get(key, '') if element is not None else ''
    return int(value) if re.fullmatch(r'-?[0-9]{1,12}', value) else default


def _color(fill, palette, default=None):
    if fill is None:
        return default
    for item in fill:
        if item.tag == 'schemeClr':
            return palette.get(item.get('val'), default)
        value = item.get('lastClr' if item.tag == 'sysClr' else 'val', '')
        if re.fullmatch('[a-fA-F0-9]{6}', value):
            return '#' + value
    return default


def _palette(theme, master):
    colors = {'dk1': '#000000', 'lt1': '#ffffff', 'accent1': '#4472c4'}
    for item in theme.findall('themeElements/clrScheme/*'):
        colors[item.tag] = _color(item, colors, colors.get(item.tag))
    mapping = master.find('clrMap')
    aliases = {'tx1': 'dk1', 'tx2': 'dk2', 'bg1': 'lt1', 'bg2': 'lt2'}
    if mapping is not None:
        aliases.update(mapping.attrib)
    for alias, key in aliases.items():
        if key in colors:
            colors[alias] = colors[key]
    return colors


def _placeholder(shape):
    return shape.find('*/nvPr/ph')


def _placeholders(root, key, default):
    return {ph.get(key, default): shape for shape in root.findall('cSld/spTree/sp')
            if (ph := _placeholder(shape)) is not None}


def _bounds(shape):
    transform = shape.find('*/xfrm')
    if transform is None:
        transform = shape.find('xfrm')
    if transform is None or transform.find('ext') is None:
        return None
    offset, size = transform.find('off'), transform.find('ext')
    return dict(x=_number(offset, 'x') / EMU_PER_POINT, y=_number(offset, 'y') / EMU_PER_POINT,
                width=_number(size, 'cx') / EMU_PER_POINT, height=_number(size, 'cy') / EMU_PER_POINT,
                rotation=_number(transform, 'rot') / 60000)


def _place_group(shape, children):
    """Map child coordinates from the group's local frame to slide points."""
    box = _bounds(shape)
    if box is None:
        return
    for axis, dim in [('x', 'width'), ('y', 'height')]:
        origin = _number(shape.find('grpSpPr/xfrm/chOff'), axis) / EMU_PER_POINT
        extent = _number(shape.find('grpSpPr/xfrm/chExt'), 'c' + axis) / EMU_PER_POINT
        if extent:
            scale = box[dim] / extent
            for child in children:
                child[axis] = box[axis] + (child[axis] - origin) * scale
                child[dim] *= scale


def _style(props, palette):
    style = {}
    if props is None:
        return style
    if props.get('sz'):
        style['size'] = min(400, max(1, _number(props, 'sz', 1800) / 100))
    for key, flag in [('b', 'bold'), ('i', 'italic'), ('u', 'underline')]:
        if props.get(key):
            style[flag] = props.get(key) not in ('0', 'false', 'none')
    color = _color(props.find('solidFill'), palette)
    if color:
        style['color'] = color
    font = props.find('latin')
    if font is not None and not font.get('typeface', '').startswith('+'):
        style['font'] = font.get('typeface', '')[:100]
    return style


def read_slide(package, number):
    presentation = _Part(package, 'ppt/presentation.xml')
    slides = presentation.root.findall('sldIdLst/sldId')
    if not slides:
        raise OfficePreviewError('This presentation has no slides.')
    number = min(number, len(slides))
    path = presentation.links.get('slide', {}).get(_reference(slides[number - 1]))
    if not path:
        raise OfficePreviewError('This slide is unavailable.')
    slide = _Part(package, path)
    layout = _Part(package, slide.related('slideLayout'))
    master = _Part(package, layout.related('slideMaster'))
    theme = master.related('theme') or presentation.related('theme')
    colors = _palette(_xml(package, theme) if theme else EMPTY, master.root)
    by_index = _placeholders(layout.root, 'idx', '0')
    by_type = _placeholders(master.root, 'type', 'obj')

    size = presentation.root.find('sldSz')
    width = _number(size, 'cx', 12192000) / EMU_PER_POINT
    height = _number(size, 'cy', 6858000) / EMU_PER_POINT
    if not 1 <= width <= 10000 or not 1 <= height <= 10000:
        raise OfficePreviewError('This presentation has an invalid slide size.')
    result = dict(kind='powerpoint', slide=number, count=len(slides), width=width, height=height,
                  background='#ffffff', elements=[], images=[], truncated=False)
    parts = set(package.namelist())
    image_ids = {}
    image_budget = MAX_IMAGE_BYTES
    paragraphs_left, runs_left = MAX_PARAGRAPHS, MAX_RUNS

    def image(part, blip):
        nonlocal image_budget
        if blip is None:
            return None
        path = part.links.get('image', {}).get(_reference(blip, 'embed'))
        if not path or path not in parts:
            return None
        if path in image_ids:
            return image_ids[path]
        if package.getinfo(path).file_size > image_budget:
            result['truncated'] = True
            return None
        data = package.read(path)
        image_budget -= len(data)
        for magic, mime in [(b'\x89PNG\r\n\x1a\n', 'png'), (b'\xff\xd8\xff', 'jpeg'), (b'GIF8', 'gif')]:
            if data.startswith(magic):
                image_ids[path] = len(result['images'])
                result['images'].append('data:image/' + mime + ';base64,' + b64encode(data).decode('ascii'))
                return image_ids[path]
        return None

    def text(body, role, template, color):
        nonlocal paragraphs_left, runs_left
        title = role in ('title', 'ctrTitle')
        category = 'titleStyle' if title else 'bodyStyle' if role in ('obj', 'body') else 'otherStyle'
        paragraphs = []
        for paragraph in body.findall('p'):
            if not paragraphs_left:
                result['truncated'] = True
                break
            paragraphs_left -= 1
            props = paragraph.find('pPr')
            level = max(0, min(8, _number(props, 'lvl')))
            tag = f'lvl{level + 1}pPr'
            settings = [master.root.find(f'txStyles/{category}/{tag}'),
                        template.find('txBody/lstStyle/' + tag), body.find('lstStyle/' + tag), props]
            style = dict(size=36 if title else 18, color=color)
            align = 'ctr' if role in ('ctrTitle', 'subTitle') else 'l'
            bullet = ''
            for setting in settings:
                if setting is None:
                    continue
                align = setting.get('algn', align)[:12]
                style.update(_style(setting.find('defRPr'), colors))
                if setting.find('buNone') is not None:
                    bullet = ''
                elif setting.find('buChar') is not None:
                    bullet = setting.find('buChar').get('char', '•')[:1]
            runs = []
            for run in paragraph:
                if run.tag not in ('r', 'fld', 'br'):
                    continue
                if not runs_left:
                    result['truncated'] = True
                    break
                runs_left -= 1
                value = '\n' if run.tag == 'br' else run.findtext('t', '')
                runs.append(dict(text=value, **_style(run.find('rPr'), colors)))
            paragraphs.append(dict(align=align, level=level, bullet=bullet, runs=runs, **style))
        return paragraphs

    def shapes(part, tree, depth=0):
        for shape in tree:
            if shape.tag not in ('sp', 'pic', 'graphicFrame', 'cxnSp', 'grpSp'):
                continue
            if len(result['elements']) >= MAX_ELEMENTS or depth > 16:
                result['truncated'] = True
                return
            if shape.tag == 'grpSp':
                start = len(result['elements'])
                shapes(part, shape, depth + 1)
                _place_group(shape, result['elements'][start:])
                continue
            ph = _placeholder(shape)
            template, role = EMPTY, ''
            if ph is not None:
                if part is not slide:
                    continue  # Master prompts and sample text are not slide content.
                template = by_index.get(ph.get('idx', '0'), EMPTY)
                inherited = _placeholder(template)
                role = ph.get('type', inherited.get('type', 'obj') if inherited is not None else 'obj')
            base = 'title' if role == 'ctrTitle' else 'body' if role in ('obj', 'subTitle') else role
            box = _bounds(shape) or _bounds(template) or _bounds(by_type.get(base, EMPTY))
            if not box:
                if shape.find('txBody') is None:
                    continue
                box = dict(x=width * .05, y=height * (.05 if base == 'title' else .25),
                           width=width * .9, height=height * (.18 if base == 'title' else .7), rotation=0)
            if shape.tag == 'graphicFrame' and shape.find('graphic/graphicData/tbl') is None:
                result['truncated'] = True
                continue
            geometry = shape.find('spPr/prstGeom')
            box['shape'] = geometry.get('prst') if geometry is not None else 'rect'
            box['fill'] = _color(shape.find('spPr/solidFill'), colors)
            if not box['fill'] and shape.find('spPr/noFill') is None:
                fill = shape.find('style/fillRef')
                if fill is not None and fill.get('idx') != '0':
                    box['fill'] = _color(fill, colors)
            box['stroke'] = _color(shape.find('spPr/ln/solidFill'), colors)
            box['image'] = image(part, shape.find('blipFill/blip'))
            if shape.tag == 'pic' and box['image'] is None:
                result['truncated'] = True
                continue
            crop = shape.find('blipFill/srcRect')
            if crop is not None:
                box['crop'] = [_number(crop, side) / 100000 for side in 'ltrb']
            body = shape.find('txBody')
            if body is not None:
                color = _color(shape.find('style/fontRef'), colors, colors['tx1'])
                box['paragraphs'] = text(body, role, template, color)
                props = body.find('bodyPr')
                anchor = 'ctr' if base == 'title' else 't'
                box['anchor'] = props.get('anchor', anchor) if props is not None else anchor
                box['insets'] = [_number(props, side + 'Ins', default) / EMU_PER_POINT
                                 for side, default in [('t', 45720), ('r', 91440), ('b', 45720), ('l', 91440)]]
            table = shape.find('graphic/graphicData/tbl')
            if table is not None:
                rows = table.findall('tr')
                result['truncated'] |= len(rows) > MAX_TABLE_ROWS
                box['table'] = []
                for row in rows[:MAX_TABLE_ROWS]:
                    cells = row.findall('tc')
                    result['truncated'] |= len(cells) > MAX_TABLE_COLUMNS
                    box['table'].append([text(cell, '', EMPTY, colors['tx1'])
                                         for cell in row.findall('tc/txBody')[:MAX_TABLE_COLUMNS]])
            result['elements'].append(box)

    for part in (master, layout, slide):
        bg = part.root.find('cSld/bg')
        if bg is not None:
            result['background'] = _color(bg.find('bgPr/solidFill'), colors,
                                          _color(bg.find('bgRef'), colors, '#ffffff'))
            result['backgroundImage'] = image(part, bg.find('bgPr/blipFill/blip'))
        tree = part.root.find('cSld/spTree')
        if tree is not None and (part is slide or slide.root.get('showMasterSp') not in ('0', 'false')):
            shapes(part, tree)
    return result
