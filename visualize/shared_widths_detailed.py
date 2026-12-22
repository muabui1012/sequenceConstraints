"""Instance-level Time/RAM tables for the isolated Shared comparison preview.

Receives the same verified, normalized records as the plots. No solver calls,
source selection, manuscript writes, or independently hard-coded measurements.
"""
from collections import Counter
from decimal import Decimal
import html
import math
from pypdf import PdfReader
from PIL import Image

from single_nurse_one import plt
from table_notation import UNITS_NOTE


METRICS = (('Time', 'real_time_s', 3), ('RAM', 'runlim_space_mib', 1))
DETAIL_NOTE = ('Bold: minimum displayed value among completed runs, including ties. '
               'TO: timeout; MO: memout; —: unavailable.')


def export_page(fig, directory, stem):
    """Retain landscape dimensions rather than the plot exporter's 6.5-in width."""
    width, height = fig.get_size_inches()
    fig.savefig(directory/(stem+'.pdf'), metadata={'Title': stem, 'Creator': 'Sequence-AMONG detailed preview',
                                                  'CreationDate': None, 'ModDate': None})
    fig.savefig(directory/(stem+'.svg'), metadata={'Title': stem, 'Date': None})
    fig.savefig(directory/(stem+'.png'), dpi=300)
    reader = PdfReader(directory/(stem+'.pdf'))
    assert len(reader.pages) == 1
    page = reader.pages[0]
    assert abs(float(page.mediabox.width)/72-width) < .001
    assert abs(float(page.mediabox.height)/72-height) < .001
    resources = page['/Resources']
    fonts = resources.get('/Font')
    fonts = fonts.get_object() if fonts is not None else {}
    assert all(font.get_object().get('/Subtype') != '/Type3' for font in fonts.values())
    xobjects = resources.get('/XObject')
    xobjects = xobjects.get_object() if xobjects is not None else {}
    assert all(obj.get_object().get('/Subtype') != '/Image' for obj in xobjects.values())
    with Image.open(directory/(stem+'.png')) as image:
        assert abs(image.width-width*300) < 1.1 and abs(image.height-height*300) < 1.1


def number(value, places):
    assert value is not None and math.isfinite(value) and value > 0
    return format(Decimal(str(value)), f'.{places}f')


def instance_key(row):
    return row['class_id'], row['nurses'], row['horizon']


def make_table(task, records, styles, summaries):
    rows = [r for r in records if r['task'] == task]
    methods = list(styles)
    keys = sorted({instance_key(row) for row in rows})
    lookup = {(instance_key(r), r['method']): r for r in rows}
    assert len(lookup) == len(keys) * len(methods)
    result = []
    wide = []
    for key in keys:
        group = [lookup[key, method] for method in methods]
        assert any(r['status'] == 'complete' for r in group)
        best = {field: min((Decimal(number(r[field], places)) for r in group
                           if r['status'] == 'complete' and r[field] is not None
                           and math.isfinite(r[field]) and r[field] > 0), default=None)
                for _, field, places in METRICS}
        counts = {r['solutions'] for r in group if r['status'] == 'complete'}
        if task == 'singleNurse-all':
            assert len(counts) == 1
        count = next(iter(counts)) if task == 'singleNurse-all' else None
        cells = []
        raw_row = dict(class_id=key[0], nurses=key[1], horizon=key[2])
        if count is not None:
            raw_row['solutions'] = count
        for method, row in zip(methods, group):
            raw_row.update({method+'_status': row['status'], method+'_time_s': row['real_time_s'],
                            method+'_peak_ram_mib': row['runlim_space_mib']})
            pair = []
            for metric, field, places in METRICS:
                if row['status'] == 'memout':
                    text = '—' if metric == 'Time' else 'MO'
                elif row['status'] == 'timeout' and metric == 'Time':
                    text = 'TO'
                elif row[field] is None or not math.isfinite(row[field]) or row[field] <= 0:
                    text = '—'
                else:
                    text = number(row[field], places)
                bold = row['status'] == 'complete' and text not in ('—', 'TO', 'MO') and Decimal(text) == best[field]
                pair.append(dict(text=text, bold=bold, status=row['status']))
            cells.append(pair)
        result.append(dict(key=key, count=count, cells=cells))
        wide.append(raw_row)
    summary = {r['method']: r for r in summaries if r['task'] == task}
    for method in methods:
        statuses = Counter(lookup[key, method]['status'] for key in keys)
        assert statuses['complete'] == summary[method]['completed']
    return dict(task=task, methods=methods, styles=styles, rows=result, wide=wide,
                summary=summary, instances=len(keys))


def identifiers(table, row):
    c, n, h = row['key']
    if table['task'].startswith('single'):
        values = ['C-'+('I'*c), str(h)]
        if table['task'] == 'singleNurse-all':
            values.append(f"{row['count']:,}")
        return values
    return [str(n), str(h)] if table['task'] == 'sequenceNurse-N' else [str(h)]


def id_headers(table):
    if table['task'].startswith('single'):
        return ['Class', 'H'] + (['#Sol'] if table['task'] == 'singleNurse-all' else [])
    return ['N', 'H'] if table['task'] == 'sequenceNurse-N' else ['H']


def summary_values(table, method, field):
    row = table['summary'][method]
    if field == 'totals':
        return [f"{row['total_time_s']:.3f}" if row['total_time_s'] is not None else '—',
                f"{row['sum_peak_ram_mib']:.1f}" if row['sum_peak_ram_mib'] is not None else '—']
    return [str(row[field])]


def page_figure(table, offset, shared_color):
    """Landscape preview; at most four complete N groups (32 rows) per page."""
    part = table['rows'][offset:offset+32]
    last = offset+len(part) == len(table['rows'])
    methods, task = table['methods'], table['task']
    n_summary = 3 if last else 0
    row_height = .18
    width = 13.0 if len(methods) > 10 else 11.69
    height = max(3.8, 1.50 + row_height*(len(part)+2+n_summary))
    assert height <= 8.27
    # Match the raster export DPI when measuring narrow numeric cells; low-DPI
    # glyph rounding otherwise overestimates long numbers at these font sizes.
    fig, ax = plt.subplots(figsize=(width, height), dpi=300)
    fig.subplots_adjust(left=0, right=1, bottom=0, top=1)
    ax.set(xlim=(0, width), ylim=(height, 0))
    ax.axis('off')
    labels = id_headers(table)
    left, right = .32, width-.32
    id_widths = [(.52 if label == 'Class' else .68 if label == '#Sol' else .36) for label in labels]
    if len(labels) == 1:
        id_widths = [.68]
    column = (right-left-sum(id_widths))/(2*len(methods))
    widths = id_widths + [column]*(2*len(methods))
    edges = [left]
    for value in widths:
        edges.append(edges[-1]+value)
    top = .68
    fontsize = 7.6 if len(methods) >= 10 else 8.4
    text_bounds = []

    def text_at(text, col, row, bold=False, color='#252A30', span=1, align='right', size=None):
        lo, hi = edges[col], edges[col+span]
        x = (lo+hi)/2 if align == 'center' else hi-.025 if align == 'right' else lo+.025
        obj = ax.text(x, top+row_height*(row+.5), text, ha=align, va='center',
                      fontsize=size or fontsize, weight='bold' if bold else 'normal', color=color)
        text_bounds.append((obj, lo, hi))

    def rule(y, x0=left, x1=right, linewidth=.5, color='#6D747A'):
        ax.plot([x0, x1], [y, y], color=color, linewidth=linewidth, solid_capstyle='butt')

    suffix = f' ({offset+1}–{offset+len(part)} of {len(table["rows"])})' if len(table['rows']) > 32 else ''
    ax.text(left, .28, task+': detailed Time/RAM results'+suffix, fontsize=11, weight='bold', va='center')
    rule(top, linewidth=.8)
    for c, label in enumerate(labels):
        text_at(label, c, .5, bold=True, align='center')
    for j, method in enumerate(methods):
        c = len(labels)+2*j
        color = shared_color if method.startswith('ladder_shared_widths') else '#252A30'
        text_at(table['styles'][method]['label'], c, 0, bold=True, color=color, span=2, align='center')
        rule(top+row_height, edges[c]+.025, edges[c+2]-.025, linewidth=.4)
        text_at('Time', c, 1, bold=True, color=color, align='center')
        text_at('RAM', c+1, 1, bold=True, color=color, align='center')
    rule(top+2*row_height)
    previous_group = None
    for i, row in enumerate(part):
        group = row['key'][0] if task.startswith('single') else row['key'][1]
        if previous_group is not None and group != previous_group:
            rule(top+(i+2)*row_height, linewidth=.3, color='#BCC0C4')
        values = identifiers(table, row)
        if i and group == previous_group and len(values) > 1:
            values[0] = ''
        for c, value in enumerate(values):
            text_at(value, c, i+2, align='left' if c == 0 else 'right')
        for j, (method, pair) in enumerate(zip(methods, row['cells'])):
            color = shared_color if method.startswith('ladder_shared_widths') else '#252A30'
            for k, cell in enumerate(pair):
                text_at(cell['text'], len(labels)+2*j+k, i+2, bold=cell['bold'], color=color)
        previous_group = group
    end = len(part)+2
    if last:
        rule(top+end*row_height)
        for i, (label, field) in enumerate((('Total / Σ', 'totals'), ('Solved', 'completed'), ('Fastest', 'fastest'))):
            text_at(label, 0, end+i, span=len(labels), align='left', size=7.3)
            for j, method in enumerate(methods):
                color = shared_color if method.startswith('ladder_shared_widths') else '#252A30'
                values = summary_values(table, method, field)
                for k, value in enumerate(values):
                    text_at(value, len(labels)+2*j+k, end+i, color=color,
                            span=1 if len(values) == 2 else 2, align='right' if len(values) == 2 else 'center')
        end += n_summary
    rule(top+end*row_height, linewidth=.8)
    note_y = top+end*row_height+.15
    ax.text(left, note_y, UNITS_NOTE, fontsize=8, va='top')
    ax.text(left, note_y+.17, DETAIL_NOTE, fontsize=7.6, va='top')
    ax.text(left, note_y+.34, 'Totals include timeouts (600 s) and incomplete-run RAM; totals with missing measurements or memout are unavailable.',
            fontsize=7.6, va='top')
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for obj, lo, hi in text_bounds:
        box = obj.get_window_extent(renderer)
        assert box.x0 >= ax.transData.transform((lo, 0))[0]-.8, ('Left cell overflow: '
            f'{obj.get_text()}; font={obj.get_fontsize()}; width_px={box.width:.2f}; '
            f'cell_px={ax.transData.transform((hi,0))[0]-ax.transData.transform((lo,0))[0]:.2f}')
        assert box.x1 <= ax.transData.transform((hi, 0))[0]+.8, f'Right cell overflow: {obj.get_text()}'
    return fig


def html_table(table):
    labels, methods = id_headers(table), table['methods']
    esc = lambda value: html.escape(str(value))
    out = ['<div class="detail-scroll"><table class="detail-table"><thead><tr>']
    out.extend('<th rowspan="2">'+esc(label)+'</th>' for label in labels)
    for method in methods:
        cls = ' class="shared-column"' if method.startswith('ladder_shared_widths') else ''
        out.append(f'<th colspan="2"{cls}>'+esc(table['styles'][method]['label'])+'</th>')
    out.append('</tr><tr>'+('<th>Time</th><th>RAM</th>'*len(methods))+'</tr></thead><tbody>')
    for row in table['rows']:
        out.append('<tr>'+''.join('<td>'+esc(value)+'</td>' for value in identifiers(table, row)))
        for method, pair in zip(methods, row['cells']):
            cls = ' class="shared-column"' if method.startswith('ladder_shared_widths') else ''
            for cell in pair:
                value = esc(cell['text'])
                if cell['bold']:
                    value = '<strong>'+value+'</strong>'
                out.append(f'<td{cls}>'+value+'</td>')
        out.append('</tr>')
    out.append('</tbody><tfoot>')
    for label, field in (('Total / Σ', 'totals'), ('Solved', 'completed'), ('Fastest', 'fastest')):
        out.append(f'<tr><th colspan="{len(labels)}">{label}</th>')
        for method in methods:
            values = summary_values(table, method, field)
            span = ' colspan="2"' if len(values) == 1 else ''
            out.extend(f'<td{span}>'+esc(value)+'</td>' for value in values)
        out.append('</tr>')
    out.append('</tfoot></table></div><p class="detail-note">'+UNITS_NOTE+' '+DETAIL_NOTE+'</p>')
    return '\n'.join(out)
