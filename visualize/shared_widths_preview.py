#!/usr/bin/env python3
"""Add the received Shared results to an isolated manuscript-style preview.

No solver calls, source-result changes, or installation into the manuscript.
Existing figure functions, fonts, palettes, axes and censoring rules are reused.
"""
import argparse
from collections import Counter, defaultdict
import csv
from functools import cache
from zipfile import ZipFile
import hashlib
import html
import json
import math
from pathlib import Path

from single_nurse_one import plt, ROOT, export
from matplotlib.lines import Line2D
from pypdf import PdfWriter, PdfReader
import theme
import single_nurse_one_lines as one_time
import single_nurse_one_ram as one_ram
import single_nurse_all as all_plot
from single_nurse_all_style import ALL_METHODS
import sequence_nurse_one as seq_one
import sequence_nurse_n as seq_many
from shared_widths_detailed import make_table, page_figure, html_table, export_page

OUTPUT = ROOT / 'visualize/output/shared_widths_preview_20261103'
OLD_AMONG = ROOT / 'results/full_result_25_10_2026'
OLD_SEQUENCE = ROOT / 'results/sequence_cadical_selection_20261102'
SINGLE = ROOT / 'results/20261103_073133_dhwad5bw'
SEQUENCE = ROOT / 'results/20261103_062722_jvz9a3tb'
TABULAR = ROOT / 'results/20261103_080939_2po1o657'
TABULAR_AUDIT = ROOT / 'results/shared_widths_tabular_audit_20261103/audit.json'
SHARED = 'ladder_shared_widths'
SHARED_TAB = SHARED+'_tab'
SHARED_STYLE = dict(label='Shared', color='#B12F36', marker='*', linestyle='-', legend_weight='bold')
TASKS = ('singleNurse-one', 'singleNurse-all', 'sequenceNurse-1', 'sequenceNurse-N')
SOURCES = {
    'single': ROOT/'visualize/output/singleNurse_summary_20261028/run_contributions.csv',
    'sequenceNurse-1': ROOT/'visualize/output/sequenceNurse_1_cadical_20261102/all_methods_data.csv',
    'sequenceNurse-N': ROOT/'visualize/output/sequenceNurse_N_cadical_20261102/all_methods_data.csv',
}


@cache
def _archived_results():
    """Read the selected JSON records once for both validation and table creation."""
    with ZipFile(ROOT / 'results/logs.zip') as logs:
        return {name: logs.read(name) for name in logs.namelist()
                if name.startswith('logs/') and name.endswith('/result.json')}


def _data(path):
    if path.is_relative_to(ROOT / 'results/logs') and not path.is_file():
        return _archived_results()[path.relative_to(ROOT / 'results').as_posix()]
    return path.read_bytes()


def read(path):
    return json.loads(_data(path).decode('utf-8-sig'))


def sha(path):
    return hashlib.sha256(_data(path)).hexdigest()


def csv_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def csv_write(path, rows):
    columns = list(dict.fromkeys(key for row in rows for key in row))
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def with_shared(methods, after, allsat=False):
    result = {}
    for name, style in methods.items():
        result[name] = style.copy()
        if name == after:
            if allsat:
                result[SHARED_TAB] = {**SHARED_STYLE, 'label': 'Shared (Tab)'}
                result[SHARED] = {**SHARED_STYLE, 'label': 'Shared (BC)', 'marker': 's', 'linestyle': '--'}
            else:
                result[SHARED] = SHARED_STYLE.copy()
    assert SHARED in result
    return result


METHODS = {task: with_shared(ALL_METHODS if task=='singleNurse-all' else theme.METHODS,
            'ladder_bc' if task=='singleNurse-all' else 'ladder', task=='singleNurse-all') for task in TASKS}


def normalized(task, method, raw, path):
    assert raw['status'] in ('complete','timeout','memout')
    return dict(task=task,method=method,class_id=int(raw.get('class_id') or 0),
        nurses=int(raw.get('n_nurses') or raw.get('nurses') or 1),horizon=int(raw['horizon']),
        status=raw['status'],solutions=raw.get('solutions'),real_time_s=raw.get('real_time_s'),
        runlim_space_mib=raw['runlim_space_mb'],timeout_s=raw['timeout_s'],
        time_marker_y_s=raw['real_time_s'] if raw['status']=='complete' else raw['timeout_s'] if raw['status']=='timeout' else None,
        n_vars=raw.get('n_vars'),n_clauses=raw.get('n_clauses'),
        result_path=path.relative_to(ROOT).as_posix(),result_sha256=sha(path))


def load():
    records=[]
    for row in csv_rows(SOURCES['single']):
        path=OLD_AMONG/row['result_path']
        if not path.exists():
            path=ROOT/row['result_path']
        assert sha(path)==row['result_sha256']
        raw=read(path)
        assert raw['status']==row['status']
        if raw['status']=='complete':
            assert raw['real_time_s']==float(row['real_time_s'])
        assert raw['runlim_space_mb']==float(row['runlim_space_mib'])
        records.append(normalized(row['task'],row['config_id'],raw,path))
    for task in TASKS[2:]:
        for row in csv_rows(SOURCES[task]):
            path=(OLD_SEQUENCE/row['result_path']).resolve()
            assert sha(path)==row['result_sha256']
            raw=read(path)
            assert raw['status']==row['status']
            if raw['status']=='complete':
                assert raw['real_time_s']==float(row['real_time_s'])
            assert raw['runlim_space_mb']==float(row['runlim_space_mib'])
            records.append(normalized(task,row['method_family'],raw,path))
    tab_audit=read(TABULAR_AUDIT)
    assert tab_audit['status']=='PASS'
    for package in (SINGLE,SEQUENCE,TABULAR):
        for path in sorted((package/'measurements').glob('*/result.json')):
            raw=read(path)
            task='singleNurse-'+raw['mode'] if package in (SINGLE,TABULAR) else raw['benchmark']
            assert raw['method']==SHARED and raw['status']=='complete'
            if package==TABULAR:
                assert (raw['solver'],raw['api'])==('TabularAllSAT',None)
                assert sha(path)==tab_audit['checked_files_sha256'][path.relative_to(ROOT).as_posix()]
                method=SHARED_TAB
            else:
                assert (raw['solver'],raw['api'])==('cadical195','direct')
                method=SHARED
            if raw['mode']=='all':
                assert raw['enumeration_complete'] is True
                assert raw['all_backend']==('tabularallsat' if package==TABULAR else 'projected')
            else:
                assert raw['validation_status']=='pass'
            records.append(normalized(task,method,raw,path))
    for task, size in zip(TASKS,(15,15,8,64)):
        subset=[r for r in records if r['task']==task]
        assert len(subset)==size*len(METHODS[task])
        keys=[(r['method'],r['class_id'],r['nurses'],r['horizon']) for r in subset]
        assert len(keys)==len(set(keys))
        grids=[{(r['class_id'],r['nurses'],r['horizon']) for r in subset if r['method']==method} for method in METHODS[task]]
        assert all(grid==grids[0] and len(grid)==size for grid in grids)
        if task=='singleNurse-all':
            for key in grids[0]:
                counts={r['solutions'] for r in subset if (r['class_id'],r['nurses'],r['horizon'])==key and r['status']=='complete'}
                assert len(counts)==1
    return records


def summarize(records):
    result=[]
    for task in TASKS:
        subset=[r for r in records if r['task']==task]
        grid=defaultdict(list)
        for row in subset:
            grid[row['class_id'],row['nurses'],row['horizon']].append(row)
        wins=Counter()
        for group in grid.values():
            completed=[r for r in group if r['status']=='complete']
            best=min(r['real_time_s'] for r in completed)
            for row in completed:
                wins[row['method']]+=row['real_time_s']==best
        for method,style in METHODS[task].items():
            group=[r for r in subset if r['method']==method]
            statuses=Counter(r['status'] for r in group)
            result.append(dict(task=task,method=method,label=style['label'],instances=len(group),
                completed=statuses['complete'],fastest=wins[method],timeouts=statuses['timeout'],memouts=statuses['memout'],
                total_time_s=None if statuses['memout'] else sum(r['real_time_s'] if r['status']=='complete' else r['timeout_s'] for r in group),
                sum_peak_ram_mib=sum(r['runlim_space_mib'] for r in group)))
    return result


def legend_inside(ax, handles, *status_handles):
    handles=[*handles,*status_handles]
    order=list(range(0,len(handles),2))+list(range(1,len(handles),2))
    item=ax.legend(handles=[handles[i] for i in order],loc='upper left',bbox_to_anchor=(0.003,0.995),
        ncol=2,fontsize=7.2,handlelength=1.2,columnspacing=0.35,handletextpad=0.3,
        labelspacing=0.16,borderaxespad=0.1,borderpad=0.2,frameon=False)
    for text in item.get_texts():
        if text.get_text().startswith(('Ladder','Shared')):
            text.set_fontweight('bold')
    ax.figure.canvas.draw()
    box,panel=item.get_window_extent(),ax.get_window_extent()
    assert panel.x0<=box.x0 and box.x1<=panel.x1 and box.y1<=panel.y1, 'Preview legend outside panel'
    highest=max(ax.transData.transform((x,y))[1] for line in handles if hasattr(line,'get_xdata')
        for x,y in zip(line.get_xdata(),line.get_ydata()) if math.isfinite(y))
    assert box.y0>highest+3, 'Preview legend overlaps data'
    return item


def emphasize(fig):
    for ax in fig.axes:
        for line in ax.lines:
            if line.get_color()==SHARED_STYLE['color']:
                line.set_linewidth(1.8)
                line.set_markersize(5.4)
                line.set_zorder(6)
    for item in [*fig.legends,*[a.get_legend() for a in fig.axes if a.get_legend() is not None]]:
        for text in item.get_texts():
            if text.get_text().startswith('Shared'):
                text.set_fontweight('bold')


def draw(records,task,metric,*,sequence_one_time_min=0.04):
    subset=[r for r in records if r['task']==task]
    selected={method:{} for method in METHODS[task]}
    for row in subset:
        if task.startswith('single'):
            selected[row['method']][row['class_id'],row['horizon']]={'result':{**row,'runlim_space_mb':row['runlim_space_mib']}}
        elif task=='sequenceNurse-1':
            selected[row['method']][row['horizon']]=row
        else:
            selected[row['method']][row['nurses'],row['horizon']]=row
    if task=='singleNurse-one':
        one_time.METHODS=one_ram.METHODS=METHODS[task]
        one_time.method_legend=one_ram.method_legend=legend_inside
        fig=one_time.runtime_figure(selected,'log') if metric=='time' else one_ram.memory_figure(selected)
    elif task=='singleNurse-all':
        all_plot.ALL_METHODS=METHODS[task]
        all_plot.method_legend=legend_inside
        fig=all_plot.plot(selected,metric)
    elif task=='sequenceNurse-1':
        seq_one.METHODS=METHODS[task]
        fig=seq_one.figure(selected,metric,time_min=sequence_one_time_min)
        for item in list(fig.legends):
            item.remove()
        handles,labels=fig.axes[0].get_legend_handles_labels()
        handles.append(Line2D([],[],linestyle='none',marker='^',markerfacecolor='none',markeredgecolor='#49515A',
            label='TO (600 s)' if metric=='time' else 'TO run',markersize=4.5))
        order=[i for col in range(3) for i in range(col,len(handles),3)]
        item=fig.legend(handles=[handles[i] for i in order],loc='upper center',ncol=3,bbox_to_anchor=(0.55,0.995),
            fontsize=8.0,handlelength=1.5,columnspacing=1.1,handletextpad=0.4,labelspacing=0.2,frameon=False)
        for text in item.get_texts():
            if text.get_text().startswith(('Ladder','Shared')):
                text.set_fontweight('bold')
        fig.canvas.draw()
        assert item.get_window_extent().y0>fig.axes[0].get_window_extent().y1+2
    else:
        no_completions=tuple(method for method in METHODS[task]
            if not any(row['status']=='complete' for row in selected[method].values()))
        fig=seq_many.plot(selected,metric,methods=METHODS[task],no_completions=no_completions)
    emphasize(fig)
    return fig


def table_figure(title,headers,cells,widths=None,colors=None,bold_cells=(),notes=''):
    height=max(2.1,0.20*len(cells)+1.0+0.17*len(notes.splitlines()))
    fig,ax=plt.subplots(figsize=(theme.WIDTH_IN,height))
    fig.subplots_adjust(left=0.015,right=0.985,bottom=0.03,top=0.9)
    ax.axis('off')
    table=ax.table(cellText=cells,colLabels=headers,colWidths=widths,loc='upper center',cellLoc='right')
    table.auto_set_font_size(False)
    table.set_fontsize(8.2)
    table.scale(1,1.15)
    for (r,c),cell in table.get_celld().items():
        cell.set_edgecolor('white')
        if r==0:
            cell.set_text_props(weight='bold')
            cell.visible_edges='TB';cell.set_edgecolor('#777777');cell.set_linewidth(0.55)
        if c==0:
            cell.set_text_props(ha='left')
        if colors and r>0 and colors[r-1]:
            cell.set_text_props(color=colors[r-1],weight='bold' if c==0 else 'normal')
        if (r-1,c) in bold_cells:
            cell.set_text_props(weight='bold')
    fig.suptitle(title,fontsize=10.5,fontweight='bold',y=0.985)
    fig.text(0.03,0.025,notes,fontsize=7.4,va='bottom')
    return fig


def summary_figure(task,summaries):
    rows=[r for r in summaries if r['task']==task]
    cells=[[r['label'],str(r['completed']),str(r['fastest']),
        f"{r['total_time_s']:.3f}" if r['total_time_s'] is not None else '\u2014',f"{r['sum_peak_ram_mib']:.1f}"] for r in rows]
    bold=[]
    for c,key,maximize in ((1,'completed',True),(2,'fastest',True),(3,'total_time_s',False),(4,'sum_peak_ram_mib',False)):
        values=[r[key] for r in rows if r[key] is not None]
        best=(max if maximize else min)(values)
        for i,row in enumerate(rows):
            if row[key]==best:
                bold.append((i,c))
    return table_figure(task,['Method','Completed','Fastest','Total time','\u03a3 Peak RAM'],cells,
        widths=[0.31,0.17,0.13,0.19,0.20],colors=[SHARED_STYLE['color'] if r['method'].startswith(SHARED) else None for r in rows],
        bold_cells=bold,notes='Time in seconds; RAM in MiB. Shared = Ladder with counter sharing across widths.\n'
        'Timeouts contribute 600 s; \u2014 means a total is unavailable because of memout.\n'
        '\u03a3 Peak RAM includes incomplete runs; it sums recorded peaks, not simultaneous memory.')


def cnf_figures(records):
    sources={
        'singleNurse':ROOT/'visualize/output/singleNurse_cnf_table_20261027/singleNurse_cnf_sizes.csv',
        'sequenceNurse-1':ROOT/'visualize/output/sequenceNurse_cnf_tables_cadical_20261102/sequenceNurse_1_cnf_sizes.csv',
        'sequenceNurse-N':ROOT/'visualize/output/sequenceNurse_cnf_tables_cadical_20261102/sequenceNurse_N_cnf_sizes.csv'}
    figures=[];data=[]
    for task,path in sources.items():
        group=csv_rows(path)
        for row in group:
            c=row.get('class','').split('-')[-1].count('I')
            n=int(row.get('nurses') or 1);h=int(row['horizon'])
            new,=[r for r in records if r['task']==('singleNurse-one' if task=='singleNurse' else task)
                and r['method']==SHARED and (r['class_id'],r['nurses'],r['horizon'])==(c,n,h)]
            row.update(shared_initial_n_vars=new['n_vars'],shared_initial_n_clauses=new['n_clauses'])
            data.append(dict(task=task,**row))
        for offset in range(0,len(group),24):
            part=group[offset:offset+24]
            cells=[];bold=[]
            for i,row in enumerate(part):
                instance=f"{row['class']}/H{row['horizon']}" if task=='singleNurse' else f"N{row.get('nurses')}/H{row['horizon']}" if task=='sequenceNurse-N' else 'H'+row['horizon']
                values=[int(row[f'{method}_initial_n_{metric}']) for method in ('de','ladder','shared') for metric in ('vars','clauses')]
                cells.append([instance,*[f'{value:,}' for value in values]])
                for metric in (0,1):
                    minimum=min(values[metric::2])
                    bold.extend((i,j+1) for j,value in enumerate(values) if j%2==metric and value==minimum)
            fig=table_figure(f'{task}: initial CNF'+(f' ({offset+1}\u2013{offset+len(part)})' if len(group)>24 else ''),
                ['Instance','DE Vars','DE Clauses','Ladder Vars','Ladder Clauses','Shared Vars','Shared Clauses'],cells,
                widths=[0.16,0.14,0.15,0.14,0.15,0.13,0.13],bold_cells=bold,
                notes='Initial full-model CNF, before solving; solver-learned clauses are excluded.\n'
                      'Bold denotes the smallest count per instance and metric.')
            figures.append((f'{task}_cnf_{offset//24+1}',fig))
    return figures,data,sources


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--overwrite',action='store_true')
    parser.add_argument('--cnf-only',action='store_true',help='Regenerate CNF tables and booklet, reusing unchanged checked plots and summaries.')
    parser.add_argument('--detailed-only',action='store_true',help='Refresh detailed Time/RAM tables and booklet, retaining all checked existing plots, summaries and CNF tables.')
    parser.add_argument('--tasks',nargs='+',choices=TASKS,help='Refresh only these task figures/tables; unchanged other tasks must match the prior snapshot.')
    parser.add_argument('--refresh-cnf',action='store_true',help='Regenerate the CNF table assets during a partial task update.')
    args=parser.parse_args()
    if sum((args.cnf_only,args.detailed_only,bool(args.tasks))) > 1:
        parser.error('--cnf-only, --detailed-only and --tasks cannot be combined')
    if OUTPUT.exists() and not args.overwrite:
        raise SystemExit('Preview exists; use --overwrite to regenerate this preview only.')
    OUTPUT.mkdir(parents=True,exist_ok=True)
    partial=bool(args.cnf_only or args.detailed_only or args.tasks)
    previous=read(OUTPUT/'manifest.json') if partial else None
    previous_records=csv_rows(OUTPUT/'all_methods_data.csv') if partial else []
    previous_summaries=csv_rows(OUTPUT/'summary.csv') if partial else []
    records=load();summaries=summarize(records)
    refresh_tasks=set(args.tasks or (() if args.cnf_only or args.detailed_only else TASKS))
    def text_rows(rows,task):
        return [{k:'' if v is None else str(v) for k,v in row.items()} for row in rows if row['task']==task]
    for task in TASKS:
        if partial and task not in refresh_tasks:
            assert text_rows(records,task)==text_rows(previous_records,task), 'Task data changed; regenerate its figures.'
            assert text_rows(summaries,task)==text_rows(previous_summaries,task), 'Task summary changed; regenerate its table.'
    csv_write(OUTPUT/'all_methods_data.csv',records)
    csv_write(OUTPUT/'summary.csv',summaries)
    (OUTPUT/'statistics.json').write_text(json.dumps({'summaries':summaries},indent=2)+'\n')
    assets=[];detail_assets=[];detail_tables={}
    with plt.rc_context(theme.STYLE):
        detail_figures={}
        for task in TASKS:
            table=make_table(task,records,METHODS[task],summaries)
            detail_tables[task]=table
            for offset in range(0,len(table['rows']),32):
                print(f'Checking layout {task}, page {offset//32+1}',flush=True)
                detail_figures[task,offset]=page_figure(table,offset,SHARED_STYLE['color'])
        for task in TASKS:
            if task not in refresh_tasks:
                for suffix,title in (('summary','summary'),('time','time'),('ram','ram')):
                    stem=task+'_'+suffix
                    for extension in ('.pdf','.svg','.png'):
                        assert sha(OUTPUT/(stem+extension))==previous['outputs_sha256'][stem+extension]
                    assets.append((stem,task+' '+title))
            else:
                fig=summary_figure(task,summaries)
                stem=task+'_summary'
                export(fig,OUTPUT,stem,task+' summary','All selected methods plus Shared; no solver timings were regenerated.')
                plt.close(fig);assets.append((stem,task+' summary'))
                for metric in ('time','ram'):
                    fig=draw(records,task,metric)
                    stem=task+'_'+metric
                    export(fig,OUTPUT,stem,task+' '+metric,'Original recorded total time or sampled peak RAM, with explicit incomplete-run markers.')
                    plt.close(fig);assets.append((stem,task+' '+metric))
            table=detail_tables[task]
            csv_write(OUTPUT/(task+'_detailed_data.csv'),table['wide'])
            task_writer=PdfWriter()
            for offset in range(0,len(table['rows']),32):
                stem=task+'_detailed_'+str(offset//32+1)
                print('Rendering '+stem,flush=True)
                fig=detail_figures.pop((task,offset))
                export_page(fig,OUTPUT,stem)
                plt.close(fig)
                assets.append((stem,task+' detailed Time/RAM'))
                detail_assets.append(stem)
                task_writer.append(PdfReader(OUTPUT/(stem+'.pdf')))
            with (OUTPUT/(task+'_detailed.pdf')).open('wb') as stream:
                task_writer.write(stream)
        cnf,data,cnf_sources=cnf_figures(records)
        csv_write(OUTPUT/'cnf_sizes.csv',data)
        refresh_cnf=not partial or args.cnf_only or args.refresh_cnf
        if not refresh_cnf:
            assert sha(OUTPUT/'cnf_sizes.csv')==previous['outputs_sha256']['cnf_sizes.csv'], 'CNF counts changed; use --refresh-cnf.'
        for stem,fig in cnf:
            if refresh_cnf:
                export(fig,OUTPUT,stem,stem,'DE, current Ladder and Shared initial full-model CNF counts.')
            else:
                for extension in ('.pdf','.svg','.png'):
                    assert sha(OUTPUT/(stem+extension))==previous['outputs_sha256'][stem+extension]
            plt.close(fig);assets.append((stem,stem))
    writer=PdfWriter()
    for stem,title in assets:
        reader=PdfReader(OUTPUT/(stem+'.pdf'))
        assert 'Shared' in reader.pages[0].extract_text(), f'Missing Shared: {stem}'
        writer.append(reader,outline_item=title)
    combined=OUTPUT/'shared_widths_comparison_preview.pdf'
    with combined.open('wb') as stream:
        writer.write(stream)
    detail_writer=PdfWriter()
    for stem in detail_assets:
        detail_writer.append(PdfReader(OUTPUT/(stem+'.pdf')),outline_item=stem)
    with (OUTPUT/'detailed_results_preview.pdf').open('wb') as stream:
        detail_writer.write(stream)
    body=['<!doctype html><html lang="en"><meta charset="utf-8"><title>Shared-widths comparison preview</title>',
        '<style>body{max-width:1080px;margin:30px auto;font:17px Georgia,serif;padding:0 20px;color:#252a30}img{width:100%;height:auto}section{margin:40px 0}table{border-collapse:collapse;width:100%;font-size:15px}td,th{padding:6px 10px;text-align:right;border-bottom:1px solid #ddd}td:first-child,th:first-child{text-align:left}.shared{color:#b12f36;font-weight:bold}p{line-height:1.5}</style>',
        '<h1>Shared-widths comparison preview</h1><p>Shared denotes Ladder with counter sharing across window widths, shown in red. Shared (Tab) uses a solid line and star markers; Shared (BC) uses a dashed line and square markers. Tab denotes TabularAllSAT; BC denotes projected blocking with CaDiCaL.</p>',
        '<p>Times are the original recorded total times. Historical singleNurse peak RAM sampling differs from the new 100-ms protocol; the preview preserves those observations. AllSAT Shared is count-only: counts agree with completed baselines, but individual schedules were not dumped.</p>',
        '<p><a href="shared_widths_comparison_preview.pdf">Download PDF</a> \u00b7 <a href="all_methods_data.csv">All observations</a> \u00b7 <a href="summary.csv">Summary data</a> \u00b7 <a href="cnf_sizes.csv">CNF counts</a></p>']
    body.append('<style>.detail-scroll{overflow-x:auto;margin:1em 0}.detail-table{width:max-content;font-variant-numeric:tabular-nums;font-size:14px}.detail-table td,.detail-table th{white-space:nowrap;padding:5px 8px}.detail-table thead th{text-align:center;border-bottom:1px solid #777}.detail-table tfoot{border-top:2px solid #777}.shared-column{color:#b12f36}.detail-note{font-size:14px}summary{cursor:pointer;font-weight:bold}</style>')
    body.append('<p><a href="detailed_results_preview.pdf">Detailed Time/RAM tables (PDF)</a></p>')
    for task in TASKS:
        body.append('<section><h2>'+task+'</h2><table><tr><th>Method</th><th>Completed</th><th>Fastest</th><th>Total time (s)</th><th>\u03a3 Peak RAM (MiB)</th></tr>')
        for row in [r for r in summaries if r['task']==task]:
            body.append('<tr'+(' class="shared"' if row['method'].startswith(SHARED) else '')+'>'+''.join('<td>'+html.escape(str(value))+'</td>' for value in
                (row['label'],row['completed'],row['fastest'],f"{row['total_time_s']:.3f}" if row['total_time_s'] is not None else '\u2014',f"{row['sum_peak_ram_mib']:.1f}"))+'</tr>')
        body.append('</table><p>Timeouts contribute 600 s; totals with memout are unavailable. RAM sums include incomplete runs.</p>')
        for metric in ('time','ram'):
            scope='methods completing at least one instance plus Shared' if task=='sequenceNurse-N' and metric=='time' else 'all manuscript methods plus Shared'
            body.append(f'<h3>{"Total time" if metric=="time" else "Peak RAM"}</h3><img src="{task}_{metric}.svg" alt="{task}: {scope}, plotted by horizon; exact values are in all_methods_data.csv">')
            if task=='sequenceNurse-N' and metric=='time':
                body.append('<p>Classic, HADDOCK, CPLEX-CP and Picat-CP completed no instance; their outcomes remain in the summary table and RAM figure.</p>')
        body.append(f'<details open><summary>Detailed Time/RAM results: {len(detail_tables[task]["rows"])} instances</summary><p><a href="{task}_detailed.pdf">Download table PDF</a> · <a href="{task}_detailed_data.csv">Full-precision table data (CSV)</a></p>')
        body.append(html_table(detail_tables[task]))
        body.append('<p class="detail-note">Totals include 600 s per timeout and recorded RAM from incomplete runs; time totals with memout are unavailable.</p></details>')
        body.append('</section>')
    body.append('<h2>Initial CNF size</h2>')
    for stem,title in assets:
        if '_cnf_' in stem:
            body.append(f'<img src="{stem}.svg" alt="{html.escape(title)}: DE, Ladder and Shared variables and clauses">')
    (OUTPUT/'index.html').write_text('\n'.join(body)+'\n',encoding='utf-8')
    manifest=dict(script_sha256=sha(Path(__file__)),detailed_script_sha256=sha(Path(__file__).with_name('shared_widths_detailed.py')),
        font=theme.FONT_PROVENANCE,shared_style=SHARED_STYLE,
        source_tables_sha256={p.relative_to(ROOT).as_posix():sha(p) for p in [*SOURCES.values(),*cnf_sources.values()]},
        new_packages=[p.relative_to(ROOT).as_posix() for p in (SINGLE,SEQUENCE,TABULAR)],
        tabular_audit_sha256=sha(TABULAR_AUDIT),
        observations=len(records),shared_observations=sum(r['method'].startswith(SHARED) for r in records),
        pdf_pages=len(assets),methods={t:list(METHODS[t]) for t in TASKS},
        detailed_tables={t:dict(instances=detail_tables[t]['instances'],methods=len(METHODS[t]),
            pages=(detail_tables[t]['instances']+31)//32,filename=t+'_detailed.pdf') for t in TASKS},
        detailed_policy='One row per instance, Time/RAM per method. Time: 3 decimals; RAM: 1 decimal. Bold: minimum displayed value among completed runs, including ties. TO in Time; MO in RAM with no completed time. Timeout RAM is numeric and excluded from minima. Full precision and all sampled peaks remain in CSV.',
        policy='Whole original selected records retained; append Shared without per-instance minima or timing corrections. Fastest uses unrounded completed total time; exact ties count for each winner.',
        ram_note='Historical singleNurse memory sampling differs; new Shared uses runlim 1.10 / 100 ms.',
        allsat_note='Shared (BC) and Shared (Tab) are separate complete 15-instance configurations. Both campaigns are count-only; solution counts match selected completed baselines.',
        timeout_policy='600 s contributes to time totals; a method with any memout has no time total. RAM sums include all recorded peaks.',
        outputs_sha256={p.name:sha(p) for p in OUTPUT.iterdir() if p.is_file() and p.name!='manifest.json'})
    (OUTPUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'output':str(OUTPUT.relative_to(ROOT)),'observations':len(records),'pages':len(assets),
        'shared_summaries':[r for r in summaries if r['method'].startswith(SHARED)]},indent=2))


if __name__=='__main__':
    main()
