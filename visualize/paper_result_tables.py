"""Regenerate the five manuscript result tables from the current approved selection.

No plots or raw records are replaced. CNF tables require --include-cnf.
--install backs up first.
"""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import re
import shutil

import paper_experiment_assets as assets

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'results/paper_selection'
PAPER = ROOT / 'results/generated_manuscript_assets'
OUT = ROOT / 'visualize/output/tables'


def digest(content): return hashlib.sha256(content).hexdigest()


def numeric_cells(text):
    # All formatted numeric cells, identifiers, row spans and bold ties must match.
    return [re.findall(r'\d+(?:\.\d+)?', line) for line in text.splitlines() if ' & ' in line]


def verify_single_summary(text, aggregates):
    """Check every displayed mean against the full selected instance set."""
    expected = {(row['task'], row['method']): row for row in aggregates}
    labels = {style['label']: method for method, style in assets.STYLES[assets.TASKS[0]].items()}
    pairs = {
        'ladder': ('ladder_tab', 'ladder_bc'),
        assets.SHARED: (assets.SHARED + '_tab', assets.SHARED),
        'pblib': ('pblib', 'pblib_bc'),
        'de_seqcounter': ('de_seqcounter_tab', 'de_seqcounter_bc'),
        'de_totalizer': ('de_totalizer_tab', 'de_totalizer_bc'),
    }

    def format_expected(row, field, places):
        if field == 'avg_time_s':
            return assets.format_summary_avg_time(row, lambda v, p: assets.format_scaled_decimal(v, p))
        if row[field] is None:
            return ''
        return assets.format_scaled_decimal(row[field], places)

    def check_target(task, current, perf_vals, cnf_vals):
        key = task, current
        assert key not in found, key
        found.add(key)
        row = expected[key]
        assert perf_vals[:2] == [str(row['completed']), str(row['fastest'])], (key, perf_vals[:2], row)
        for value, (field, places) in zip(perf_vals[2:], [('avg_time_s', 3), ('avg_peak_ram_mib', 1)]):
            formatted = format_expected(row, field, places)
            assert value == formatted, (key, field, value, formatted)
        for value, (field, places) in zip(cnf_vals, [('avg_variables', 0), ('avg_initial_clauses', 0)]):
            formatted = format_expected(row, field, places)
            assert value == formatted, (key, field, value, formatted)

    found, method, last_cnf = set(), None, None
    for line in text.splitlines():
        if ' & ' not in line:
            continue
        plain = re.sub(r'\\textbf\{([^{}]*)\}', r'\1', line)
        plain = re.sub(r'\\multirow\{2\}\{\*\}\{([^{}]*)\}', r'\1', plain)
        cells = [cell.strip() for cell in re.split(r'\s*&\s*', re.sub(r'\\\\\s*$', '', plain))]
        if len(cells) == 12:
            if cells[0] not in labels and cells[5] != 'BC':
                continue
            if cells[0]:
                method = labels[cells[0]]
                last_cnf = cells[10:12]
                check_target(assets.TASKS[0], method, cells[1:5], last_cnf)
                assert cells[5] == ('Tab' if method in pairs else ''), (method, cells[5])
                all_method = pairs[method][0] if method in pairs else method
                check_target(assets.TASKS[1], all_method, cells[6:10], last_cnf)
            else:
                assert cells[1:5] == ['', '', '', ''] and cells[10:12] == ['', ''], cells
                check_target(assets.TASKS[1], pairs[method][1], cells[6:10], last_cnf)
            continue
        if len(cells) != 14 or cells[0] not in labels and cells[7] != 'BC':
            continue
        if cells[0]:
            method = labels[cells[0]]
            check_target(assets.TASKS[0], method, cells[1:5], cells[5:7])
        all_method = pairs[method][cells[7] == 'BC'] if method in pairs else method
        check_target(assets.TASKS[1], all_method, cells[8:12], cells[12:14])
    assert found == set(expected)


def sequence_n_body_rows(text):
    """Preserve complete data cells while allowing repeated longtable headers and page breaks."""
    result = []
    for line in text.splitlines():
        if ' & ' in line and (
            re.match(r'^(?:\\multirow\{8\}\{\*\}\{\d+\}|\d+|)\s*&\s*\d+', line)
            or re.match(r'^(?:\\multirow\{16\}\{\*\}\{\d+\}|)\s*&\s*(?:\\multirow\{2\}\{\*\}\{\d+\}|)\s*&\s*(?:Time|RAM)\b', line)
            or any(tag in line for tag in ('Solved', r'{\#S}', r'{\#F}', '{Total Time}', '{Total RAM}'))
        ):
            result.append(re.sub(r'\\\\\*?\s*$', '', line).rstrip())
    assert result, 'No sequenceNurse-N data rows found'
    return result


def verify_sequence_summary(previous, aggregates):
    """Preserve existing values while permitting row/column order and sum/mean changes."""
    compact_layout = r'\#Var & \#Cl' in previous or r'\#Var and \#Cl are in thousands.' in previous
    header = next((line for line in previous.splitlines() if 'Benchmark & Encoding & Solved' in line), None)
    if header is None:
        expected = {(row['task'], assets.STYLES[row['task']][row['method']]['label']):row for row in aggregates}
        labels = {label for task, label in expected}
        found = set()
        for line in previous.splitlines():
            if ' & ' not in line:
                continue
            cells = [re.sub(r'\\textbf\{([^{}]*)\}', r'\1', cell).strip()
                     for cell in re.split(r'\s*&\s*', re.sub(r'\\\\\s*$', '', line))]
            cells[0] = cells[0].replace(r'\shortstack[l]{Ladder-\\Separate}', 'Ladder-Separate')
            if cells[0] not in labels:
                continue
            assert len(cells) in (9, 13)
            width = (len(cells)-1)//2
            for index, task in enumerate(assets.TASKS[2:]):
                key = task, cells[0]
                assert key not in found
                found.add(key)
                row = expected[key]
                group = cells[1+width*index:1+width*(index+1)]
                assert group[0] in (str(row['completed']), f"{row['completed']}/{row['instances']}")
                assert group[1] == str(row['fastest'])
                if compact_layout:
                    metrics = [('avg_time_s', 3, 1), ('avg_peak_ram_mib', 0, 1)]
                    if width == 6:
                        metrics += [('avg_variables', 1, 1000), ('avg_initial_clauses', 1, 1000)]
                else:
                    metrics = [('avg_time_s', 3, 1), ('avg_peak_ram_mib', 1, 1)]
                    if width == 6:
                        metrics += [('avg_variables', 0, 1), ('avg_initial_clauses', 0, 1)]
                for value, (field, places, scale) in zip(group[2:], metrics):
                    if field == 'avg_time_s':
                        formatted = assets.format_summary_avg_time(row, lambda v, p: assets.format_scaled_decimal(v, p))
                    elif row[field] is None:
                        formatted = '' if field in ('avg_variables', 'avg_initial_clauses') else '--'
                    else:
                        formatted = assets.format_scaled_decimal(row[field], places, scale=scale)
                    assert value == formatted, (key, field, value, formatted)
        assert found == set(expected)
        return
    time_field = 'total_time_s' if 'Total time' in header else 'avg_time_s'
    metrics = [(time_field, 3)]
    if header.index('RAM') < header.index('variables'):
        metrics += [('avg_peak_ram_mib', 1), ('avg_variables', 0), ('avg_initial_clauses', 0)]
    else:
        metrics += [('avg_variables', 0), ('avg_initial_clauses', 0), ('avg_peak_ram_mib', 1)]
    expected = {(row['task'], assets.STYLES[row['task']][row['method']]['label']):row
                for row in aggregates if row['avg_variables'] is not None}
    found, task = set(), None
    for line in previous.splitlines():
        if ' & ' not in line:
            continue
        cells = [re.sub(r'\\textbf\{([^{}]*)\}', r'\1', cell).strip()
                 for cell in re.split(r'\s*&\s*', re.sub(r'\\\\\s*$', '', line))]
        if len(cells) != 7 or re.fullmatch(r'\d+/\d+', cells[2]) is None:
            continue
        match = re.search(r'\\textit\{(sequenceNurse-[1N])\}', cells[0])
        if match:
            task = match[1]
        key = task, cells[1]
        assert key in expected and key not in found, key
        found.add(key)
        row = expected[key]
        assert cells[2] == f"{row['completed']}/{row['instances']}"
        for value, (field, places) in zip(cells[3:], metrics):
            formatted = f"{row[field].quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP):,.{places}f}"
            assert value == formatted, (key, field, value, formatted)
    assert found == set(expected)


def main():
    global OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install', action='store_true')
    parser.add_argument('--de-baselines', action='store_true',
                        help='Use the current metrics-v2 selection and expanded DE-BDD/DE-Seq/DE-Tot comparison.')
    parser.add_argument('--only', choices=[*assets.TASKS, 'summary', 'sequence-summary', 'detailed'])
    parser.add_argument('--sequence-only', action='store_true',
                        help='Only the two Sequence tables, with Ladder-Separate; leave singleNurse unchanged.')
    parser.add_argument('--include-cnf', action='store_true',
                        help='Also regenerate CNF tables (all three, or only sequenceNurse-N with --only).')
    parser.add_argument('--supplementary-only', action='store_true',
                        help='With --de-baselines, regenerate supplementary tables without the main summaries.')
    parser.add_argument('--output-directory', type=Path)
    parser.add_argument('--source-selection', type=Path,
                        help='Selection directory for the DE comparison, including summary.csv.')
    parser.add_argument('--review-diff', action='store_true',
                        help='Write a unified table diff instead of creating LaTeX files.')
    args = parser.parse_args()
    if args.output_directory is None:
        args.output_directory = ROOT/'visualize/output/tables' if args.de_baselines else OUT
    if (args.source_selection or args.review_diff) and not args.de_baselines:
        parser.error('--source-selection and --review-diff require --de-baselines')
    if args.review_diff and args.install:
        parser.error('--review-diff cannot be combined with --install')
    if args.supplementary_only and (not args.de_baselines or args.only is not None):
        parser.error('--supplementary-only requires --de-baselines and cannot be combined with --only')
    if args.de_baselines:
        from paper_de_tables import run
        return run(args)
    if args.only == 'detailed':
        parser.error('--only detailed requires --de-baselines')
    if args.include_cnf and args.only not in (None, 'sequenceNurse-N'):
        parser.error('--include-cnf supports all tables or --only sequenceNurse-N')
    if args.sequence_only and args.only is not None:
        parser.error('--sequence-only cannot be combined with --only')
    OUT = args.output_directory.resolve()
    assert OUT.is_relative_to(ROOT/'visualize/output')
    OUT.mkdir(parents=True, exist_ok=True)
    assets.configure_picat_sat()
    assets.SOURCE_SELECTION = SOURCE
    rows, _ = assets.selected.load(selection=SOURCE, styles=assets.INPUT_STYLES)
    summaries = assets.selected.summaries(rows, selection=SOURCE, styles=assets.INPUT_STYLES)
    assert all(r['fastest'] == 0 for r in summaries if r['method'] == 'ladder_noshare')
    def generate():
        payload = {}
        if args.only == 'sequence-summary':
            payload['Sections/evaluationResource/sequence_sat_summary.tex'] = assets.sequence_sat_summary_table(rows)
            return payload
        tasks = assets.TASKS[2:] if args.sequence_only else assets.TASKS
        selected = [r for r in rows if r['method'] in assets.STYLES[r['task']]]
        for task in tasks:
            if args.only is not None and args.only != task:
                continue
            relative = 'Sections/evaluationResource/' + assets.FOLDERS[task] + '/' + assets.STEMS[task] + '_detailed.tex'
            payload[relative] = assets.detail_table(task, assets.make_table(task, selected, assets.STYLES[task], summaries))
        if not args.sequence_only and (args.only is None or args.only == 'summary'):
            payload['Sections/evaluationResource/amongNurse_1/singleNurse_summary.tex'] = assets.summary_table(summaries, rows)
        if args.include_cnf:
            for task in (tasks if args.only is None else ('sequenceNurse-N',)):
                if task == 'singleNurse-all':
                    continue
                stem = 'singleNurse' if task == 'singleNurse-one' else assets.STEMS[task]
                relative = 'Sections/evaluationResource/' + assets.FOLDERS[task] + '/' + stem + '_cnf_sizes.tex'
                payload[relative] = assets.cnf_table(task, selected)
        return payload

    legacy_payload = {} if args.only == 'sequence-summary' else generate()
    assets.include_ladder_separate()
    payload = generate()
    for relative, text in payload.items():
        text = text.replace('% Generated by visualize/paper_experiment_assets.py --picat-sat.',
                            '% Generated by visualize/paper_result_tables.py.')
        previous = (PAPER/relative).read_text() if (PAPER/relative).exists() else None
        if relative.endswith('/singleNurse_summary.tex'):
            assert previous is not None
            if 'Total\\\\time' in previous:
                assert numeric_cells(previous) == numeric_cells(assets.legacy_summary_table(summaries))
            else:
                verify_single_summary(previous, assets.single_nurse_aggregates(rows))
            verify_single_summary(text, assets.single_nurse_aggregates(rows))
        elif args.only == 'sequence-summary':
            if previous is not None:
                verify_sequence_summary(previous, assets.sequence_summary_aggregates(rows))
        else:
            assert previous is not None
            reference = text if r'\shortstack{Ladder\\Separate}' in previous else legacy_payload[relative]
            if 'sequenceNurse_n/' in relative:
                assert sequence_n_body_rows(previous) == sequence_n_body_rows(reference), relative
            else:
                assert numeric_cells(previous) == numeric_cells(reference), relative
        assert 'Completed' not in text
        for line in text.splitlines():
            if ' & ' in line and 'Ladder' in line:
                if relative.endswith('amongNurse_all/singleNurse_all_detailed.tex'):
                    assert r'\shortstack{Ladder\\(Tab)}' in line
                elif 'sequenceNurse' not in relative:
                    assert r'\shortstack{Ladder' not in line
        payload[relative] = text.encode('utf-8')
        (OUT/Path(relative).name).write_bytes(payload[relative])
    report = dict(selection=SOURCE.relative_to(ROOT).as_posix(),
        source_sha256=digest((SOURCE/'all_methods_data.csv').read_bytes()),
        generator_sha256=digest((ROOT/'visualize/paper_experiment_assets.py').read_bytes()),
        existing_numeric_cells_verified=True, additional_method='Ladder-Separate',
        raw_method_id='ladder_noshare', additional_records=72,
        tables=len(payload), installed=False)
    if args.only == 'sequence-summary':
        aggregates = assets.sequence_summary_aggregates(rows)
        assets.selected.previous.csv_write(OUT/'sequence_sat_summary.csv', aggregates)
        report.update(summary_rows=len(aggregates), summary_records=720,
                      timeout_policy='Each timeout contributes its 600-second limit before averaging; all instances contribute to means.',
                      row_order=[row['method'] for row in aggregates[:10]],
                      displayed_metrics=['completed', 'fastest', 'avg_time_s', 'avg_peak_ram_mib', 'avg_variables', 'avg_initial_clauses'],
                      memory_limit_policy='Mean time unavailable for any method group containing a memory-limit termination; observed peak RAM retained.')
    if args.only == 'summary':
        aggregates = assets.single_nurse_aggregates(rows)
        assets.selected.previous.csv_write(OUT/'singleNurse_summary.csv', aggregates)
        report.update(summary_rows=len(aggregates), summary_records=315,
                      additional_method=None, raw_method_id=None, additional_records=0,
                      timeout_policy='Each timeout contributes 600 seconds before averaging over all 15 instances.',
                      displayed_metrics=['completed', 'fastest', 'avg_time_s', 'avg_peak_ram_mib', 'avg_variables', 'avg_initial_clauses'],
                      cnf_scope='Pre-solving CNF; blocking and learned clauses excluded; identical counts verified across OneSAT/Tab/BC per instance and encoding.')
    if args.install:
        backup = OUT/('before_install_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
        protected = {p:digest(p.read_bytes()) for p in PAPER.rglob('*') if p.is_file()
            and p.suffix in ('.tex','.bib','.sty','.cls','.bst','.pdf')
            and p.relative_to(PAPER).as_posix() not in payload}
        for relative in [*payload, 'main.pdf']:
            p = PAPER/relative
            if not p.exists():
                continue
            dest = backup/relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p,dest)
        for relative, content in payload.items():
            target = PAPER/relative
            if relative != 'Sections/evaluation.tex' and target.exists() and b'\r\n' in target.read_bytes():
                content = content.replace(b'\n',b'\r\n')
            target.write_bytes(content)
        assert all(digest(p.read_bytes()) == h for p,h in protected.items())
        report.update(installed=True, backup=backup.relative_to(ROOT).as_posix(),
            installed_sha256={p:digest((PAPER/p).read_bytes()) for p in payload},
            protected_files_verified=len(protected))
    (OUT/'manifest.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))


if __name__ == '__main__': main()
