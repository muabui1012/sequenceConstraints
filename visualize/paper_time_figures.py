"""Generate the approved four runtime figures; --install replaces only their PDFs."""
from collections import Counter
import argparse
import csv
from decimal import Decimal
import hashlib
import json
import math
import shutil
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE_OUT = ROOT / 'visualize/output/paper_time_figures'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output-directory', type=Path, default=ROOT / 'visualize/output/figures')
parser.add_argument('--source-csv', type=Path, default=ROOT / 'results/paper_selection/all_methods_data.csv')
parser.add_argument('--sequence-only', action='store_true', help='Generate and install only the two Sequence runtime figures.')
parser.add_argument('--highlight-fastest', action=argparse.BooleanOptionalAction, default=True)
parser.add_argument('--install', action='store_true', help='Back up and replace only the four manuscript time PDFs.')
args = parser.parse_args()
OUT = args.output_directory.resolve()
assert OUT.is_relative_to(ROOT / 'visualize/output')
OUT.mkdir(parents=True, exist_ok=True)
SOURCE = args.source_csv.resolve()
REGISTRY = ROOT / 'visualize/paper_time_styles.json'
sys.path.insert(0, str(ROOT / 'visualize'))

import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator
from matplotlib.transforms import Bbox
from pypdf import PdfReader, PdfWriter
import manuscript_fonts

if all((manuscript_fonts.FONT_DIR / filename).is_file() for filename in manuscript_fonts.FONT_FILES):
    font_cache = BASE_OUT / 'font_cache'
    font_cache.mkdir(parents=True, exist_ok=True)
    for filename in manuscript_fonts.FONT_FILES:
        dest = font_cache / filename
        content = (manuscript_fonts.FONT_DIR / filename).read_bytes()
        if not dest.exists() or dest.read_bytes() != content:
            dest.write_bytes(content)
    manuscript_fonts.FONT_DIR = font_cache
import theme

ORDER = ('ladder', 'ladder_shared_widths', 'pblib', 'de_seqcounter', 'de_totalizer', 'picat_sat', 'gurobi',
         'cplex_mip', 'cplex_cp', 'classic', 'haddock')
SEQ_ORDER = (*ORDER[:2], 'ladder_noshare', *ORDER[2:])
ALL_ORDER = ('ladder_tab', 'ladder_bc', 'ladder_shared_widths_tab',
             'ladder_shared_widths', 'pblib', 'pblib_bc', 'de_seqcounter_tab', 'de_seqcounter_bc',
             'de_totalizer_tab', 'de_totalizer_bc', 'picat_sat',
             'gurobi', 'cplex_mip', 'cplex_cp', 'classic', 'haddock')
TASKS = ('singleNurse-one', 'singleNurse-all', 'sequenceNurse-1', 'sequenceNurse-N')
if args.sequence_only:
    TASKS = TASKS[2:]
SINGLE_HS = (40, 50, 60, 70, 80)
SEQ_HS = (40, 60, 80, 84, 100, 112, 140, 168)
NS = (30, 40, 50, 60, 70, 80, 100, 120)

# Runtime figures share one explicit color/order registry, independent of previews.
registry = json.loads(REGISTRY.read_text())
one_styles, all_styles = registry['one_solution'], registry['all_solutions']
assert tuple(one_styles) == SEQ_ORDER and tuple(all_styles) == ALL_ORDER
assert one_styles['ladder']['color'] == '#23618A'
assert one_styles['ladder_shared_widths']['color'] == '#549665'

with SOURCE.open(encoding='utf-8-sig', newline='') as stream:
    rows = list(csv.DictReader(stream))
selection_policy = json.loads((SOURCE.parent/'selection.json').read_text())
assert len(rows) == selection_policy['all_method_records'] == 1269
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == selection_policy['outputs']['all_methods_data.csv']
source_record_count = len(rows)
rows = [r for r in rows if r['task'] in TASKS]


def method_order(task):
    return ALL_ORDER if task == 'singleNurse-all' else SEQ_ORDER if task.startswith('sequence') else ORDER


indexed = {}
grids = {}
for task in TASKS:
    methods = method_order(task)
    grid = ([(c, 1, h) for c in (1, 2, 3) for h in SINGLE_HS]
            if task.startswith('single') else
            [(0, n, h) for n in ((1,) if task == 'sequenceNurse-1' else NS) for h in SEQ_HS])
    grids[task] = grid
    expected = {(task, m, *key) for m in methods for key in grid}
    selected = [r for r in rows if r['task'] == task]
    assert len(selected) == len(expected)
    for row in selected:
        key = (task, row['method'], int(row['class_id']), int(row['nurses']), int(row['horizon']))
        assert key in expected and key not in indexed
        assert row['status'] in {'complete', 'timeout', 'memout'}
        assert float(row['timeout_s']) == 600
        if row['status'] == 'complete':
            assert math.isfinite(float(row['real_time_s'])) and 0 < float(row['real_time_s']) <= 600
        indexed[key] = row
    assert {k for k in indexed if k[0] == task} == expected

# Exact selected decimal runtimes, no rounding or tolerance-based ties.
fastest_methods = {}
for task in TASKS:
    methods = method_order(task)
    for cell in grids[task]:
        complete = [(m, Decimal(indexed[(task, m, *cell)]['real_time_s'])) for m in methods
                    if indexed[(task, m, *cell)]['status'] == 'complete']
        assert complete
        minimum = min(t for _, t in complete)
        fastest_methods[(task, *cell)] = {m for m, t in complete if t == minimum}

plt.rcParams.update({**theme.STYLE, 'font.size': 8.5,
                     'figure.dpi': 160, 'savefig.dpi': 300})
figures = []
plotted = []


def export(fig, stem, task, kind, *, page_width_in=None, **details):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for obj in fig.findobj(matplotlib.text.Text):
        if obj.get_visible() and obj.get_text():
            bb = obj.get_window_extent(renderer)
            if bb.width and bb.height:
                assert (bb.x0 >= -1 and bb.y0 >= -1 and
                        bb.x1 <= fig.bbox.width + 1 and bb.y1 <= fig.bbox.height + 1), (stem, obj.get_text())
    width = fig.get_figwidth()
    height = fig.get_figheight()
    page_width_in = width if page_width_in is None else page_width_in
    padding = (page_width_in - width) / 2
    # Center narrower artwork on the manuscript's graphics canvas.
    export_box = Bbox.from_extents(-padding, 0, width + padding, height) if padding else None
    for suffix in ('pdf', 'png'):
        fig.savefig(OUT / (stem + '.' + suffix), bbox_inches=export_box, facecolor='white')
    figures.append(dict(stem=stem, task=task, kind=kind,
                        width_in=float(page_width_in), height_in=float(height), **details))
    plt.close(fig)
    page = PdfReader(OUT / (stem + '.pdf')).pages[0]
    assert math.isclose(float(page.mediabox.width) / 72, figures[-1]['width_in'])
    assert math.isclose(float(page.mediabox.height) / 72, figures[-1]['height_in'])
    objects = page['/Resources'].get('/XObject', {})
    if hasattr(objects, 'get_object'):
        objects = objects.get_object()
    raster_images = [name for name, ref in objects.items() if ref.get_object().get('/Subtype') == '/Image']
    assert not raster_images, (stem, raster_images)
    figures[-1]['pdf_raster_images'] = 0


def heatmap(task, stem, bounds, ticks):
    styles = all_styles if task == 'singleNurse-all' else one_styles
    methods = list(method_order(task))
    nrows = len(methods)
    multiple_nurses = task == 'sequenceNurse-N'
    if multiple_nurses:
        bands = [[(f'$N={n}$', [(0, n, h) for h in SEQ_HS]) for n in block]
                 for block in (NS[:4], NS[4:])]
    else:
        bands = [[(label, [(c, 1, h) for h in SINGLE_HS])
                  for c, label in ((1, 'C-I'), (2, 'C-II'), (3, 'C-III'))]]
    row_in = .12 if multiple_nurses else .13
    band_height = row_in * nrows
    band_gap = .48
    # The LaTeX caption names the benchmark. Allow room only for the group labels.
    bottom_in, top_in = (.50 if multiple_nurses else .43), .27
    plot_height = band_height * len(bands) + band_gap * (len(bands) - 1)
    height = bottom_in + top_in + plot_height
    fig = plt.figure(figsize=(5.10 if multiple_nurses else 6.5, height))
    plot_right = .861 if multiple_nurses else .847
    cmap = matplotlib.colormaps['YlGnBu']
    norm = LogNorm(*bounds)
    statuses = Counter()
    axes = []
    for band_no, groups in enumerate(bands):
        cells = [cell for _, group_cells in groups for cell in group_cells]
        ncols = len(cells)
        band_bottom = bottom_in + (len(bands) - 1 - band_no) * (band_height + band_gap)
        left = .205 if multiple_nurses else .19
        ax = fig.add_axes([left, band_bottom / height, plot_right - left, band_height / height])
        axes.append(ax)
        for i, method in enumerate(methods):
            for j, cell in enumerate(cells):
                record = indexed[(task, method, *cell)]
                status = record['status']
                statuses[status] += 1
                t = float(record['real_time_s']) if status == 'complete' else None
                if status == 'complete':
                    assert bounds[0] <= t <= bounds[1]
                    face = cmap(norm(t))
                else:
                    face = '#e8e8e8' if status == 'timeout' else '#686868'
                ax.add_patch(Rectangle((j - .5, i - .5), 1, 1, facecolor=face,
                                       edgecolor='white', linewidth=.3))
                if status == 'timeout':
                    ax.plot(j, i, marker='x', color='#686868', ms=3.0, mew=.5)
                elif status == 'memout':
                    ax.plot(j, i, marker='D', color='white', mfc='none', ms=2.7, mew=.45)
                fastest = method in fastest_methods[(task, *cell)]
                if args.highlight_fastest and fastest:
                    assert status == 'complete'
                    ax.add_patch(Rectangle((j - .455, i - .455), .91, .91,
                                           facecolor='none', edgecolor='#202020',
                                           linewidth=.8, zorder=6))
                plotted.append(dict(task=task, method=method, class_id=cell[0], nurses=cell[1],
                                    horizon=cell[2], status=status, completed_time_s=t,
                                    visual_kind='heatmap', band=band_no, column=j, row=i,
                                    fastest=fastest))
        ax.set(xlim=(-.5, ncols - .5), ylim=(nrows - .5, -.5))
        ax.set_yticks(range(nrows), [styles[m]['label'] for m in methods], fontsize=8.1)
        for label, method in zip(ax.get_yticklabels(), methods):
            if method.startswith('ladder'):
                label.set_color(styles[method]['color'])
                label.set_weight(styles[method].get('legend_weight', 'normal'))
        ax.set_xticks(range(ncols), [str(cell[2]) for cell in cells],
                      fontsize=7 if ncols > 20 else 8.1)
        ax.tick_params(axis='both', length=0, pad=2)
        if multiple_nurses:
            # Alternate two rows so each horizon is distinct at print size.
            for label in ax.get_xticklabels()[1::2]:
                label.set_y(-.115 / band_height)
        offset = 0
        for label, group_cells in groups:
            ax.text((offset + len(group_cells) / 2) / ncols,
                    1 + .105 / band_height, label, transform=ax.transAxes,
                    ha='center', va='bottom', fontsize=9.3, weight='bold')
            if offset:
                ax.axvline(offset - .5, color='white', lw=2.3)
            offset += len(group_cells)
        # Fixed family boundaries, independent of the observed results.
        for method in ('picat_sat', 'cplex_mip'):
            ax.axhline(methods.index(method) + .5, color='white', lw=1.1)
        if band_no == len(bands) - 1:
            ax.set_xlabel('Horizon H (days)', fontsize=8.5, labelpad=4)
        for spine in ax.spines.values():
            spine.set_visible(False)
    status_handles = []
    if args.highlight_fastest:
        status_handles.append(Rectangle((0, 0), 1, 1, facecolor='none',
                                        edgecolor='#202020', linewidth=.8, label='Fastest'))
    if statuses['timeout']:
        status_handles.append(Line2D([], [], color='#686868', marker='x', ls='', ms=4, label='Timeout'))
    if statuses['memout']:
        status_handles.append(Line2D([], [], color='#686868', marker='D', mfc='none', ls='', ms=4, label='Memout'))
    legend_size = 6.9 if multiple_nurses else 7.5
    legend_height = (.124 if multiple_nurses else .135) * len(status_handles)
    scale_height = min(1.75 if multiple_nurses else 2.10, plot_height - legend_height - .39)
    sidebar_bottom = bottom_in + (plot_height - scale_height - legend_height - .39) / 2
    scale_bottom = sidebar_bottom + legend_height + .11
    scale_left = .882 if multiple_nurses else .872
    cbax = fig.add_axes([scale_left, scale_bottom / height, .018, scale_height / height])
    cb = fig.colorbar(matplotlib.cm.ScalarMappable(norm=norm, cmap=cmap), cax=cbax)
    if cb.solids is not None:
        cb.solids.set_rasterized(False)
        cb.solids.set_edgecolor('face')
    cb.set_ticks(ticks, labels=[f'{v:g}' for v in ticks])
    cb.ax.yaxis.set_minor_locator(NullLocator())
    cb.ax.tick_params(labelsize=6.9 if multiple_nurses else 7.4, length=2, pad=2)
    cb.outline.set_linewidth(.45)
    fig.text(.932 if multiple_nurses else .918, (scale_bottom + scale_height + .09) / height,
             'Total time (s)\nLog scale', ha='center', va='bottom',
             fontsize=7.2 if multiple_nurses else 7.8)
    if status_handles:
        fig.legend(handles=status_handles, loc='lower left',
                   bbox_to_anchor=(scale_left - .006, sidebar_bottom / height), borderaxespad=0,
                   borderpad=.18, frameon=False, fontsize=legend_size,
                   handletextpad=.45, labelspacing=.3, handlelength=1.3)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for ax in axes:
        boxes = [label.get_window_extent(renderer) for label in ax.get_xticklabels()]
        assert not any(a.overlaps(b) for i, a in enumerate(boxes) for b in boxes[i + 1:]), task
    export(fig, stem, task, 'heatmap', page_width_in=6.5,
           color_bounds_seconds=list(bounds),
           color_ticks_seconds=ticks, method_order=methods, statuses=dict(statuses),
           instances=len(grids[task]), legend='Categorical TO/MO symbols, never completed runtimes.')


def sequence_one_line():
    task = 'sequenceNurse-1'
    # Reserve a right column for the legend and keep the plot height.
    height = 2.55
    fig, ax = plt.subplots(figsize=(6.5, height))
    fig.subplots_adjust(left=.09, right=.80, bottom=.59 / height, top=.96)
    ax.set(xlim=(35, 173), yscale='log', ylim=(.02, 1000))
    ax.set_xticks(SEQ_HS)
    ax.yaxis.set_major_locator(FixedLocator((.02, .05, .1, .5, 1, 5, 10, 50, 100, 600)))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{v:g}'))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.tick_params(axis='both', labelsize=7.8)
    ax.set_axisbelow(True)
    ax.grid(axis='y', color='#DFE4EA', linewidth=.5)
    ax.spines[['top', 'right']].set_visible(False)
    ax.axhline(600, color='#686F78', linewidth=.75, linestyle=(0, (4, 3)), zorder=1)
    handles = []
    for i, method in enumerate(SEQ_ORDER):
        style = one_styles[method]
        values = []
        for j, h in enumerate(SEQ_HS):
            row = indexed[task, method, 0, 1, h]
            value = float(row['real_time_s']) if row['status'] == 'complete' else math.nan
            values.append(value)
            if row['status'] == 'timeout':
                ax.scatter(h, 600, marker='^', s=29, facecolors='none',
                           edgecolors=style['color'], linewidths=.9, zorder=7)
            plotted.append(dict(task=task, method=method, class_id=0, nurses=1, horizon=h,
                                status=row['status'], completed_time_s=value if math.isfinite(value) else None,
                                visual_kind='line', band=0, column=j, row=i))
        # Text emphasis is independent of line thickness and marker size.
        proposed = method in ('ladder', 'ladder_shared_widths')
        line, = ax.plot(SEQ_HS, values, color=style['color'], marker=style['marker'],
                        linestyle=style['linestyle'], label=style['label'],
                        linewidth=1.65 if proposed else 1.05,
                        markersize=4.6 if proposed else 3.9,
                        markeredgecolor='white', markeredgewidth=.35, zorder=5 if proposed else 3)
        assert tuple(line.get_xdata()) == SEQ_HS
        assert all(.02 < v < 1000 for v in values if math.isfinite(v))
        handles.append(line)
    handles.append(Line2D([], [], marker='^', color='#686F78', markerfacecolor='none',
                          linestyle='', markersize=5, label='TO (600 s)'))
    legend = ax.legend(handles=handles, loc='center left', bbox_to_anchor=(1.025, .5),
                       borderaxespad=0, fontsize=7.5, handlelength=1.55,
                       handletextpad=.45, labelspacing=.35, borderpad=.3, frameon=False)
    label_weights = {style['label']: style.get('legend_weight', 'normal')
                     for style in one_styles.values()}
    for label in legend.get_texts():
        label.set_weight(label_weights.get(label.get_text(), 'normal'))
    ax.set_xlabel('Horizon H (days)', labelpad=5)
    ax.set_ylabel('Total time (s, log scale)', labelpad=5)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    legend_box = legend.get_window_extent(renderer)
    axes_box = ax.get_window_extent(renderer)
    assert axes_box.x1 + 3 < legend_box.x0 and legend_box.x1 < fig.bbox.x1
    legend_labels = [label.get_text() for label in legend.get_texts()]
    assert legend_labels == [one_styles[m]['label'] for m in SEQ_ORDER] + ['TO (600 s)']
    legend_boxes = [label.get_window_extent(renderer) for label in legend.get_texts()]
    assert all(a.y0 > b.y1 for a, b in zip(legend_boxes, legend_boxes[1:]))
    tick_boxes = [label.get_window_extent(renderer) for label in ax.get_xticklabels()]
    assert all(a.x1 < b.x0 for a, b in zip(tick_boxes, tick_boxes[1:]))
    fastest = {}
    for h in SEQ_HS:
        complete = [indexed[task, m, 0, 1, h] for m in SEQ_ORDER
                    if indexed[task, m, 0, 1, h]['status'] == 'complete']
        fastest[h] = min(complete, key=lambda r: float(r['real_time_s']))['method']
    assert set(fastest.values()) == {'picat_sat'}
    export(fig, '03_sequenceNurse_1_time', task, 'line', method_order=list(SEQ_ORDER),
           legend_rows=[[label] for label in legend_labels], instances=8, fastest_by_horizon=fastest)


if not args.sequence_only:
    heatmap('singleNurse-one', '01_singleNurse_one_time', (.015, 1), [.02, .05, .1, .2, .5, 1])
    heatmap('singleNurse-all', '02_singleNurse_all_time', (.015, 600), [.02, .1, 1, 10, 100, 600])
sequence_one_line()
heatmap('sequenceNurse-N', '04_sequenceNurse_N_time', (.3, 600), [.3, 1, 10, 100, 600])

# Check every displayed datum against exactly one selected run.
assert len(plotted) == len(rows) == (864 if args.sequence_only else 1269)
keys = set()
for point in plotted:
    key = (point['task'], point['method'], point['class_id'], point['nurses'], point['horizon'])
    assert key not in keys
    keys.add(key)
    source = indexed[key]
    assert point['status'] == source['status']
    assert point['completed_time_s'] == (float(source['real_time_s']) if source['status'] == 'complete' else None)
assert keys == set(indexed)

writer = PdfWriter()
for figure in figures:
    writer.append(OUT / (figure['stem'] + '.pdf'), outline_item=figure['task'])
bundle_name = 'sequence_time_figures.pdf' if args.sequence_only else 'all_four_time_figures.pdf'
with (OUT / bundle_name).open('wb') as stream:
    writer.write(stream)
assert len(PdfReader(OUT / bundle_name).pages) == len(figures)

for name, exported_rows in [('source_rows.csv', rows), ('plotted_points.csv', plotted)]:
    with (OUT / name).open('w', newline='') as stream:
        fields = list(dict.fromkeys(k for row in exported_rows for k in row))
        csv_writer = csv.DictWriter(stream, fieldnames=fields)
        csv_writer.writeheader()
        csv_writer.writerows(exported_rows)

summaries = []
for task in TASKS:
    styles = all_styles if task == 'singleNurse-all' else one_styles
    for method in method_order(task):
        selected = [r for r in rows if r['task'] == task and r['method'] == method]
        counts = Counter(r['status'] for r in selected)
        summaries.append(dict(task=task, method=method, label=styles[method]['label'],
                              instances=len(selected), complete=counts['complete'],
                              timeout=counts['timeout'], memout=counts['memout']))
manifest = dict(source=SOURCE.relative_to(ROOT).as_posix(),
                arguments=sys.argv[1:], highlight_fastest=args.highlight_fastest,
                fastest_definition='Exact minimum selected total runtime among all completed configurations for the same task/instance; ties receive all borders.',
                fastest_counts={task: dict(Counter(m for key, winners in fastest_methods.items()
                                                  if key[0] == task for m in winners)) for task in TASKS},
                source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                method_styles_sha256=hashlib.sha256(REGISTRY.read_bytes()).hexdigest(),
                source_records=source_record_count, selected_records=len(rows), plotted_records=len(plotted), matched_keys=len(keys),
                figures=figures, summaries=summaries, fonts=theme.FONT_PROVENANCE,
                transformations='No runtime normalization, aggregation or smoothing. Fixed instance order. Independent stated log color ranges per task.',
                display_alias='Raw ladder_noshare is displayed as Ladder-Separate on the two Sequence tasks; singleNurse has no duplicate row.',
                uncertainty='One selected run per method-instance; no statistical uncertainty inferred.',
                installed_into_manuscript=bool(args.install),
                versions=dict(python=sys.version, matplotlib=matplotlib.__version__))
manifest['output_sha256'] = {p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                             for p in OUT.iterdir() if p.suffix in {'.pdf', '.png', '.csv'}}
if args.install:
    # Explicit installation never writes LaTeX, RAM plots, tables, or raw results.
    targets = {
        'singleNurse-one': 'amongNurse_1/singleNurse_one_total_time.pdf',
        'singleNurse-all': 'amongNurse_all/singleNurse_all_total_time.pdf',
        'sequenceNurse-1': 'sequenceNurse_1/sequenceNurse_1_total_time.pdf',
        'sequenceNurse-N': 'sequenceNurse_n/sequenceNurse_N_total_time.pdf',
    }
    resource_root = ROOT / 'results/generated_manuscript_assets'
    backup_dir = OUT / ('before_install_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    installed = []
    for figure in figures:
        source = OUT / (figure['stem'] + '.pdf')
        target = resource_root / targets[figure['task']]
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if target.exists() and target.read_bytes() != source.read_bytes():
            backup = backup_dir / targets[figure['task']]
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, backup)
        shutil.copyfile(source, target)
        assert hashlib.sha256(target.read_bytes()).hexdigest() == digest
        installed.append(dict(path=target.relative_to(ROOT).as_posix(), sha256=digest))
    manifest['installed_files'] = installed
    manifest['backup_directory'] = backup_dir.relative_to(ROOT).as_posix() if backup_dir.exists() else None
(OUT / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
(OUT / 'README.md').write_text('''# Runtime figures from the selected whole runs

1. singleNurse-one: 11 methods x 15 instances; heatmap, log color range 0.015--1 s.
2. singleNurse-all: 16 configurations x 15 instances; heatmap, log color range 0.015--600 s.
   Tab then BC remain adjacent rows for Ladder, Ladder-Cross, DE-BDD, DE-Seq and DE-Tot.
3. sequenceNurse-1: 12 methods x 8 horizons; numeric-H line plot with the legend on the right.
   Picat has the lowest selected total runtime on 8/8 instances.
4. sequenceNurse-N: 12 methods x 64 instances; heatmap in two bands grouped by N then H,
   log color range 0.3--600 s.

The figures use Times-family fonts at the manuscript's 6.5-inch text width.
The sequenceNurse-N heatmap uses 5.1-inch artwork centred on the 6.5-inch canvas.
Method order: Ladder, Ladder-Cross, DE-BDD, DE-Seq, DE-Tot, Picat, Gurobi, CPLEX-MIP,
CPLEX-CP, Classic, HADDOCK. Ladder is blue (#23618A); Cross is green (#549665).
The two Sequence tasks additionally include Ladder-Separate after Ladder-Cross.
Its raw ID is ladder_noshare, with a pink (#D870A5) dashed line and pentagon markers.
Heatmap color denotes absolute completed runtime, not method identity or speedup.
Each heatmap has its own explicit log color scale; equal colors between figures
do not imply equal runtime. Timeout and memout remain categorical cross/diamond
symbols. The vertical scale and status legend are on the right of each heatmap.
Timeouts are gaps and hollow triangles at 600 s in the line plot.

`all_four_time_figures.pdf` contains all four vector figures, one per page.
With --sequence-only, only the two Sequence figures and sequence_time_figures.pdf
are generated and installed; both singleNurse figures are left unchanged.
Individual same-stem PDFs/PNGs are exported together. Source rows, all displayed
plotted observations and a hash manifest are retained beside the figures.
No raw results or LaTeX sources are modified. By default, figures are previews.
With --install, only the four manuscript runtime PDFs are backed up and replaced.

Reproduce in the existing WSL plotting environment, from repository root:

    python -B visualize/paper_time_figures.py
''', encoding='utf-8')

cards = []
for figure in figures:
    cards.append(f'<section><h2>{figure["task"]}</h2><img src="{figure["stem"]}.png" alt="{figure["kind"]} of total runtime on {figure["task"]}"><p><a href="{figure["stem"]}.pdf">Vector PDF</a></p></section>')
(OUT / 'index.html').write_text('''<!doctype html><meta charset="utf-8"><title>Runtime figure previews</title>
<style>body{max-width:1100px;margin:28px auto;padding:0 20px;font:17px Georgia,serif;color:#252a30}img{width:100%;height:auto}section{margin:36px 0}h2{font-size:21px}</style>
<h1>Runtime figure previews</h1><p>Same approved records; separate log color scales per heatmap. See manifest for installation status.</p>
<p><a href="''' + bundle_name + '''">Combined vector figures</a></p>''' + '\n'.join(cards), encoding='utf-8')
print(json.dumps(dict(output=str(OUT), selected_records=len(rows), plotted_records=len(plotted),
                      figures=[{k:v for k,v in f.items() if k in ('stem','width_in','height_in','kind')} for f in figures]), indent=2))
