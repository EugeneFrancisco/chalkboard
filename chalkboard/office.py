"""Read-only previews of Word, Excel and PowerPoint files."""
from __future__ import annotations

from io import BytesIO
import posixpath
import re
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile
import zlib

OFFICE_SUFFIXES = {'.docx': 'word', '.xlsx': 'excel', '.pptx': 'powerpoint'}
MAX_PACKAGE_BYTES = 32 * 1024 * 1024
MAX_PART_BYTES = 4 * 1024 * 1024
MAX_WORD_BLOCKS = 400
MAX_TABLE_ROWS = 60
MAX_TABLE_COLUMNS = 20
MAX_SHEET_ROWS = 200
MAX_SHEET_COLUMNS = 40
CELL_ADDRESS = re.compile(r'([A-Z]{1,3})([1-9][0-9]{0,6})')


class OfficePreviewError(ValueError):
    pass


def read_preview(data, kind, sheet=0, *, slide=1):
    try:
        with ZipFile(BytesIO(data)) as package:
            if kind == 'powerpoint':
                from .powerpoint import read_slide
                return read_slide(package, slide)
            return _word(package) if kind == 'word' else _excel(package, sheet)
    except (BadZipFile, KeyError, ET.ParseError, UnicodeError, RuntimeError, EOFError, zlib.error) as exc:
        raise OfficePreviewError('This Office file could not be previewed. It may be damaged or encrypted.') from exc


def read_xml(package, part):
    with package.open(part) as stream:
        data = stream.read(MAX_PART_BYTES + 1)
    if len(data) > MAX_PART_BYTES:
        raise OfficePreviewError('An Office file section exceeds the 4 MB preview limit.')
    encoding = 'utf-16' if data.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'
    text = data.decode(encoding)
    if '<!DOCTYPE' in text or '<!ENTITY' in text:
        raise OfficePreviewError('This Office file uses an unsupported XML declaration.')
    root = ET.fromstring(text)
    namespace = root.tag.rpartition('}')[0] + '}' if root.tag.startswith('{') else ''
    return root, namespace


def _word(package):
    document, ns = read_xml(package, 'word/document.xml')
    body = document.find(ns + 'body')
    if body is None:
        raise OfficePreviewError('This Word file has no document body.')

    def paragraph(element):
        style_property = element.find(ns + 'pPr/' + ns + 'pStyle')
        style = style_property.get(ns + 'val', '') if style_property is not None else ''
        runs = []
        for run in element.iter(ns + 'r'):
            parts = []
            for item in run:
                if item.tag == ns + 't':
                    parts.append(item.text or '')
                elif item.tag in (ns + 'br', ns + 'cr'):
                    parts.append('\n')
                elif item.tag == ns + 'tab':
                    parts.append('\t')
            if not parts:
                continue
            value = {'text': ''.join(parts)}
            props = run.find(ns + 'rPr')
            if props is not None:
                for name, tag in (('bold', 'b'), ('italic', 'i'), ('underline', 'u')):
                    prop = props.find(ns + tag)
                    if prop is not None and prop.get(ns + 'val') not in ('0', 'false', 'off', 'none'):
                        value[name] = True
                size = props.find(ns + 'sz')
                half_points = size.get(ns + 'val', '') if size is not None else ''
                if re.fullmatch(r'[0-9]{1,3}', half_points):
                    value['points'] = max(6, min(48, int(half_points) / 2))
            runs.append(value)
        return {'type': 'paragraph', 'style': style, 'runs': runs}

    blocks = []
    truncated = False
    for block in body:
        if len(blocks) >= MAX_WORD_BLOCKS:
            truncated = True
            break
        if block.tag == ns + 'p':
            blocks.append(paragraph(block))
        elif block.tag == ns + 'tbl':
            rows = []
            source_rows = block.findall(ns + 'tr')
            truncated |= len(source_rows) > MAX_TABLE_ROWS
            for row in source_rows[:MAX_TABLE_ROWS]:
                cells = row.findall(ns + 'tc')
                truncated |= len(cells) > MAX_TABLE_COLUMNS
                rows.append([[paragraph(p) for p in cell.findall(ns + 'p')]
                             for cell in cells[:MAX_TABLE_COLUMNS]])
            blocks.append({'type': 'table', 'rows': rows})
    return {'kind': 'word', 'blocks': blocks, 'truncated': truncated}


def _excel(package, index):
    workbook, ns = read_xml(package, 'xl/workbook.xml')
    relationships, _ = read_xml(package, 'xl/_rels/workbook.xml.rels')
    targets = {}
    for rel in relationships:
        target = rel.get('Target', '')
        if rel.get('Type', '').endswith('/worksheet') and rel.get('TargetMode') != 'External' and target:
            part = posixpath.normpath(target.lstrip('/') if target.startswith('/') else 'xl/' + target)
            if part.startswith('xl/'):
                targets[rel.get('Id')] = part

    sheets = []
    for sheet in workbook.findall(ns + 'sheets/' + ns + 'sheet'):
        if sheet.get('state', 'visible') != 'visible':
            continue
        relation = next((value for key, value in sheet.attrib.items() if key.endswith('}id')), None)
        if relation in targets:
            sheets.append((sheet.get('name', 'Worksheet'), targets[relation]))
    if not sheets:
        raise OfficePreviewError('This workbook has no visible worksheets.')
    if not 0 <= index < len(sheets):
        raise OfficePreviewError('This worksheet is unavailable.')

    worksheet, ws = read_xml(package, sheets[index][1])
    shared = []
    if 'xl/sharedStrings.xml' in package.namelist():
        strings, ss = read_xml(package, 'xl/sharedStrings.xml')
        shared = [_spreadsheet_text(item, ss) for item in strings.findall(ss + 'si')]

    cells = {}
    row_count = column_count = 0
    truncated = False
    for cell in worksheet.iter(ws + 'c'):
        address = CELL_ADDRESS.fullmatch(cell.get('r', ''))
        if address is None:
            continue
        letters, digits = address.groups()
        row, column = int(digits), 0
        for letter in letters:
            column = column * 26 + ord(letter) - ord('A') + 1
        value = cell.findtext(ws + 'v')
        formula = cell.findtext(ws + 'f', default='')
        kind = cell.get('t')
        if kind == 'inlineStr':
            value = _spreadsheet_text(cell.find(ws + 'is'), ws)
        if value is None and not formula:
            continue
        if row > MAX_SHEET_ROWS or column > MAX_SHEET_COLUMNS:
            truncated = True
            continue
        if kind == 's':
            shared_index = int(value) if value and re.fullmatch(r'[0-9]{1,8}', value) else -1
            value = shared[shared_index] if 0 <= shared_index < len(shared) else ''
        elif kind == 'b' and value in ('0', '1'):
            value = 'TRUE' if value == '1' else 'FALSE'
        result = {'text': (value or ('=' + formula if formula else ''))[:1000]}
        if formula:
            result['formula'] = '=' + formula[:1000]
        cells[f'{row}:{column}'] = result
        row_count, column_count = max(row_count, row), max(column_count, column)
    return {
        'kind': 'excel', 'sheets': [name for name, _ in sheets], 'active': index,
        'rows': row_count, 'columns': column_count, 'cells': cells, 'truncated': truncated,
    }


def _spreadsheet_text(element, ns):
    if element is None:
        return ''
    return ''.join((child.text or '') if child.tag == ns + 't' else child.findtext(ns + 't', default='')
                   for child in element if child.tag in (ns + 't', ns + 'r'))
