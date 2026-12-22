"""Expanded DE comparison for the nine approved manuscript tables.

Called by paper_result_tables.py --de-baselines. Reuses existing formatting and
validated raw loader; no solver calls or prose rewrites.
"""
import copy
import csv
from difflib import unified_diff
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import paper_experiment_assets as assets


def grouped_allsat(table):
    """Pair Tab/BC under each encoding to retain a compact portrait table."""
    task = 'singleNurse-all'
    methods = table['methods']
    pairs = [('ladder','ladder_tab','ladder_bc'),
        (assets.SHARED,assets.SHARED+'_tab',assets.SHARED),('pblib','pblib','pblib_bc'),
        ('de_seqcounter','de_seqcounter_tab','de_seqcounter_bc'),('de_totalizer','de_totalizer_tab','de_totalizer_bc')]
    assert methods[:10]==[method for _,tab,bc in pairs for method in (tab,bc)]
    registry = json.loads((assets.ROOT/'visualize/paper_time_styles.json').read_text())['one_solution']
    first = [r'\multirow{2}{*}{'+label+'}' for label in ('Class','$H$',r'\#Sol','Metric')]
    first += [r'\multicolumn{2}{c}{'+registry[family]['label']+'}' for family,_,_ in pairs]
    for method in methods[10:]:
        label = registry[method]['label']
        if method in ('cplex_cp','cplex_mip'):
            prefix,suffix = label.rsplit('-',1)
            label = r'\shortstack{'+prefix+r'\\'+suffix+'}'
        first.append(r'\multirow{2}{*}{'+label+'}')
    second = ['']*4+['Tab','BC']*5+['']*6
    header = [' & '.join(first)+r' \\',
        ' '.join(r'\cmidrule(lr){'+str(5+2*i)+'-'+str(6+2*i)+'}' for i in range(5)),
        ' & '.join(second)+r' \\']
    lines = assets.detail_table(task,table).splitlines()
    indices = [i for i,line in enumerate(lines) if line.startswith(r'\shortstack{Class')]
    assert len(indices) == 2  # First-page and continued-page longtable headings.
    for index in reversed(indices):
        lines[index:index+1] = header
    return '\n'.join(lines)+'\n'


def detailed_numeric_cells(content):
    """Exclude only the new summary/total rows when checking existing table cells."""
    return [re.findall(r'\d+(?:\.\d+)?', line) for line in canonical_table_rows(content)
            if ' & ' in line and not any(label in line for label in ('{Total Time}', '{Total RAM}', r'{\#F}'))]


def table_body(content):
    """Ignore repeated headings/notes when checking data and summary rows."""
    if r'\endlastfoot' in content:
        return content.split(r'\endlastfoot', 1)[1].split(r'\end{longtable}', 1)[0]
    return content.split(r'\midrule', 1)[1].split(r'\end{tabular}', 1)[0]


def canonical_table_rows(content):
    """Expand merged Class identifiers while retaining every formatted data cell."""
    rows, current_class = [], None
    for line in table_body(content).splitlines():
        if ' & ' not in line:
            continue
        cells = line.rstrip(' *\\').split(' & ')
        match = re.fullmatch(r'\\multirow\{\d+\}\{\*\}\{(C-I+)\}', cells[0])
        if match:
            current_class = match[1]
        if current_class and (match or not cells[0].strip()):
            cells[0] = current_class
        rows.append(' & '.join(cells))
    return rows


def run(args):
    root = assets.ROOT
    out = args.output_directory.resolve()
    assert out.is_relative_to(root/'visualize/output')
    out.mkdir(parents=True,exist_ok=True)
    assets.configure_de_baselines()
    if args.source_selection:
        assets.SOURCE_SELECTION = args.source_selection.resolve()
    rows,policy = assets.selected.load(selection=assets.SOURCE_SELECTION,styles=assets.INPUT_STYLES)
    summaries = assets.selected.summaries(rows,selection=assets.SOURCE_SELECTION,styles=assets.INPUT_STYLES)
    assert len(rows)==1269 and len(summaries)==51
    single = assets.single_nurse_aggregates(rows)
    sequence = assets.sequence_summary_aggregates(rows)
    assert len(single)==27 and len(sequence)==24
    agg_lookup = {(row['task'], row['method']): row for row in (*single, *sequence)}
    payload,models = {},{}
    tasks = assets.TASKS[2:] if args.sequence_only else assets.TASKS
    for task in tasks:
        if args.only not in (None, 'detailed', task):
            continue
        table = assets.make_table(task,rows,assets.STYLES[task],summaries)
        for method in table['methods']:
            assert table['summary'][method]['fastest'] == agg_lookup[task, method]['fastest'], (task, method)
        assert sum(table['summary'][m]['fastest'] for m in table['methods']) == table['instances'], task
        models[task] = table
        name = assets.FOLDERS[task]+'/'+assets.STEMS[task]+'_detailed.tex'
        payload[name] = grouped_allsat(table) if task=='singleNurse-all' else assets.detail_table(task,table)
    from paper_result_tables import sequence_n_body_rows, verify_sequence_summary, verify_single_summary
    if 'sequenceNurse_n/sequenceNurse_N_detailed.tex' in payload:
        sequence_n_body_rows(payload['sequenceNurse_n/sequenceNurse_N_detailed.tex'])
    if not args.supplementary_only and not args.sequence_only and args.only in (None,'summary'):
        payload['amongNurse_1/singleNurse_summary.tex'] = assets.summary_table(summaries,rows)
        verify_single_summary(payload['amongNurse_1/singleNurse_summary.tex'], single)
    if not args.supplementary_only and args.only in (None,'sequence-summary'):
        payload['sequence_sat_summary.tex'] = assets.sequence_sat_summary_table(rows)
        verify_sequence_summary(payload['sequence_sat_summary.tex'], sequence)
    if args.include_cnf:
        for task in tasks:
            if task=='singleNurse-all' or args.only not in (None,task):
                continue
            stem = 'singleNurse' if task=='singleNurse-one' else assets.STEMS[task]
            payload[assets.FOLDERS[task]+'/'+stem+'_cnf_sizes.tex'] = assets.cnf_table(task,rows)
    if args.only is None and not args.sequence_only and args.include_cnf:
        assert len(payload)==(7 if args.supplementary_only else 9)
    if args.supplementary_only:
        for name, content in payload.items():
            assert r'\begin{longtable}' in content and r'\begin{table}' not in content
            if (assets.RESOURCE/name).exists():
                previous = (assets.RESOURCE/name).read_text(encoding='utf-8-sig')
                assert canonical_table_rows(previous) == canonical_table_rows(content), name
    if args.only == 'detailed':
        assert len(payload) == len(tasks)
        for name, content in payload.items():
            if (assets.RESOURCE/name).exists():
                previous = (assets.RESOURCE/name).read_text(encoding='utf-8-sig')
                assert detailed_numeric_cells(previous) == detailed_numeric_cells(content), name
    changes = []
    for name,content in payload.items():
        for label in ('DE-BDD','DE-Seq','DE-Tot'):
            assert label in content, (name,label)
        assert not re.search(r'(?<![-\w])DE(?:\s*&|\s*\()',content)
        assert 'Completed' not in content
        if args.review_diff:
            current = (assets.RESOURCE/name).read_text(encoding='utf-8-sig')
            changes.extend(unified_diff(current.splitlines(True), content.splitlines(True),
                                        fromfile='current/'+name, tofile='proposed/'+name))
        else:
            dest = out/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_text(content,encoding='utf-8')
    if args.review_diff:
        (out/'tables.diff').write_text(''.join(changes), encoding='utf-8')
    for name,aggregates in (('single_summary.csv',single),('sequence_summary.csv',sequence)):
        with (out/name).open('w',encoding='utf-8',newline='') as stream:
            writer = csv.DictWriter(stream,fieldnames=list(dict.fromkeys(k for row in aggregates for k in row)))
            writer.writeheader()
            writer.writerows(aggregates)
    # Full per-cell models preserve statuses, values and highlights used by TeX.
    (out/'detailed_cell_models.json').write_text(json.dumps(models,default=str,indent=2)+'\n',encoding='utf-8')
    report = dict(source=assets.SOURCE_SELECTION.relative_to(root).as_posix(),
        source_sha256=assets.sha(assets.SOURCE_SELECTION/'all_methods_data.csv'),
        source_records=len(rows),raw_hashes_checked=len(rows),method_order={t:list(assets.STYLES[t]) for t in assets.TASKS},
        tables=len(payload),single_summary_rows=len(single),sequence_summary_rows=len(sequence),
        existing_detail_cells_verified=args.only=='detailed' or args.supplementary_only,
        existing_supplementary_cells_verified=args.supplementary_only,
        supplementary_only=args.supplementary_only,
        detail_total_fields=['total_time_s', 'sum_peak_ram_mib'],
        cnf_single_backend_identity_checked=True,
        generator_files={f:assets.sha(root/'visualize'/f) for f in ('paper_de_tables.py','paper_experiment_assets.py','paper_result_tables.py','table_notation.py','shared_widths_preview_selected.py','paper_time_styles.json')},
        installed=False,installed_files=[])
    if args.install:
        backup = out/('before_install_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
        for name,content in payload.items():
            target = assets.RESOURCE/name
            if target.exists():
                saved = backup/name
                saved.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(target,saved)
            target.write_text(content,encoding='utf-8')
            assert assets.sha(target)==assets.sha(out/name)
            report['installed_files'].append(dict(path=target.relative_to(root).as_posix(),sha256=assets.sha(target)))
        report.update(installed=True,backup_directory=backup.relative_to(root).as_posix())
    (out/'manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))
