"""Export reproducible PNG/SVG charts from an existing four-method benchmark."""
import argparse
import csv
import json
import math
from pathlib import Path
import statistics

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.ticker import ScalarFormatter
import numpy as np

METHODS = ['byte_compare', 'full_hash', 'multi_stage', 'chunk_based']
LABELS = ['Byte comparison', 'Full hashing', 'Multi-stage', 'Chunk-based']
COLORS = ['#64748b', '#0072B2', '#009E73', '#CC79A7']
MARKERS = ['o', 's', '^', 'D']
THREADS = [1, 2, 4, 8]

def export(root, output):
    with (root/'summary.csv').open(encoding='utf-8', newline='') as stream:
        summary = list(csv.DictReader(stream))
    with (root/'raw.csv').open(encoding='utf-8', newline='') as stream:
        raw = list(csv.DictReader(stream))
    metadata = json.loads((root/'metadata.json').read_text(encoding='utf-8'))
    datasets = metadata['datasets']
    lookup = {(r['method'], r['dataset'], int(r['threads'])): r for r in summary}
    if len(lookup) != len(summary) or len(summary) != len(METHODS)*len(datasets)*len(THREADS):
        raise ValueError('Incomplete or duplicate benchmark configurations')
    for method in METHODS:
        for dataset in datasets:
            for count in THREADS:
                row = lookup[method, dataset, count]
                samples = [r for r in raw if r['method']==method and r['dataset']==dataset and int(r['threads'])==count]
                if sorted(int(r['run']) for r in samples) != list(range(1, metadata['repeats']+1)):
                    raise ValueError('Invalid measured samples')
                times = [float(r['seconds']) for r in samples]
                median = statistics.median(times)
                baseline = float(lookup[method, dataset, 1]['median_seconds'])
                for key, actual in [('median_seconds', median), ('min_seconds', min(times)),
                                    ('max_seconds', max(times)), ('speedup', baseline/median),
                                    ('efficiency_percent', baseline/median/count*100)]:
                    if not math.isclose(float(row[key]), actual, rel_tol=1e-9, abs_tol=1e-10):
                        raise ValueError('Invalid summary value: '+key)
                if row['correct'] != 'True' or any(r['correct'] != 'True' for r in samples):
                    raise ValueError('Benchmark contains failed correctness results')
    output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':11, 'axes.spines.top':False,
                         'axes.spines.right':False, 'axes.titleweight':'bold', 'svg.fonttype':'none',
                         'axes.labelcolor':'#334155', 'text.color':'#172554', 'axes.edgecolor':'#cbd5e1'})
    saved = []
    def save(fig, name):
        for suffix in ('png', 'svg'):
            path = output/(name+'.'+suffix)
            fig.savefig(path, dpi=170, facecolor='white', bbox_inches='tight')
            saved.append(path.name)
        plt.close(fig)
    def grid(ax):
        ax.grid(axis='y', alpha=.22)
        ax.set_axisbelow(True)
    def lines(ax, dataset, key, scale=1, uncertainty=False):
        for method, label, color, marker in zip(METHODS,LABELS,COLORS,MARKERS):
            rows = [lookup[method,dataset,p] for p in THREADS]
            ys = [float(r[key])*scale for r in rows]
            ax.plot(THREADS,ys,label=label,color=color,marker=marker,lw=2,
                    linestyle='--' if method=='byte_compare' else '-')
            if uncertainty:
                ax.fill_between(THREADS,[float(r['min_seconds'])*scale for r in rows],
                                [float(r['max_seconds'])*scale for r in rows],color=color,alpha=.10)
        ax.set_xticks(THREADS)
        ax.set_xlabel('Số luồng yêu cầu')
        grid(ax)

    fig, axes = plt.subplots(2,2,figsize=(15,10))
    fig.suptitle('D2 — 8 file × 8 MiB: thời gian và khả năng mở rộng', fontsize=19, y=.98)
    lines(axes[0,0],'d2_large','median_seconds',1000,True)
    axes[0,0].set(title='Thời gian toàn chương trình',ylabel='Median (ms)')
    axes[0,0].set_ylim(bottom=0)
    lines(axes[0,1],'d2_large','speedup')
    axes[0,1].axhline(1,color='#94a3b8',lw=1)
    axes[0,1].set(title='Tỷ số T(1) / T(p)',ylabel='Tỷ số (×)',ylim=(0,1.8))
    lines(axes[1,0],'d2_large','efficiency_percent')
    axes[1,0].set(title='Tỷ số thời gian / số luồng yêu cầu',ylabel='Hiệu suất (%)',ylim=(0,110))
    ax = axes[1,1]
    for i,(method,label,color) in enumerate(zip(METHODS,LABELS,COLORS)):
        actual=[]
        for p in THREADS:
            data=json.loads((root/method/'d2_large'/f'threads_{p}_01.json').read_text(encoding='utf-8'))
            actual.append(data.get('threads_actual',data.get('metrics',{}).get('threads_actual_max')))
        ax.bar(np.arange(4)+(i-1.5)*.19,actual,width=.18,color=color,label=label)
    ax.set_xticks(np.arange(4),THREADS)
    ax.set(title='Worker thực tế tối đa trong lượt đo đầu',xlabel='Số luồng yêu cầu',ylabel='Worker thực tế',ylim=(0,9))
    grid(ax)
    handles,labels=axes[0,0].get_legend_handles_labels()
    fig.legend(handles,labels,loc='upper center',bbox_to_anchor=(.5,.935),ncol=4,frameon=False)
    fig.text(.04,.025,'Median 7 lượt • vùng màu: min–max (không phải khoảng tin cậy) • warm-cache WSL2\n'
             'Byte comparison trên D2 chỉ có 1 worker: tỷ số dao động của nó không chứng minh tăng tốc OpenMP.',fontsize=10)
    fig.subplots_adjust(top=.86,bottom=.14,hspace=.45,wspace=.27)
    save(fig,'01-d2-scaling')

    fig,ax=plt.subplots(figsize=(11,10))
    values=np.array([[float(lookup[m,d,4]['median_seconds'])*1000 for m in METHODS] for d in datasets])
    mesh=ax.imshow(values,cmap='YlGnBu',norm=LogNorm(vmin=values.min(),vmax=values.max()),aspect='auto')
    ax.set_xticks(range(4),LABELS)
    ax.set_yticks(range(len(datasets)),datasets)
    ax.tick_params(length=0,pad=10)
    for j in range(len(datasets)):
        for i in range(4):
            ax.text(i,j,f'{values[j,i]:,.1f}',ha='center',va='center',fontsize=12,
                    color='white' if values[j,i]>200 else '#172554')
    bar=fig.colorbar(mesh,ax=ax,pad=.04,shrink=.7)
    bar.set_label('Median (ms) — thang màu logarit')
    fig.suptitle('Toàn bộ dataset — yêu cầu 4 luồng',fontsize=19,y=.98)
    ax.set_title('Số trong ô là thời gian thực (ms); thấp hơn là nhanh hơn',pad=22,fontsize=11)
    fig.text(.1,.025,'7 lượt đo/cấu hình • màu log để thể hiện D1 chậm hơn nhiều\n'
             'Cùng số luồng yêu cầu không đồng nghĩa cùng số worker hữu ích; không dùng bảng này làm OpenMP speedup.',fontsize=10)
    fig.subplots_adjust(top=.89,bottom=.13,left=.19,right=.94)
    save(fig,'02-all-datasets-runtime')

    fig,axes=plt.subplots(3,4,figsize=(19,12))
    for ax,dataset in zip(axes.flat,datasets):
        lines(ax,dataset,'median_seconds',1000)
        ax.set_title(dataset)
        ax.set_ylabel('Median (ms)')
        ax.set_ylim(bottom=0)
        ax.tick_params(labelsize=9)
    axes.flat[-1].axis('off')
    axes.flat[-1].legend(handles,labels,loc='center',frameon=False,fontsize=12)
    fig.suptitle('Thời gian theo số luồng yêu cầu — 11 dataset',fontsize=20,y=.99)
    fig.text(.04,.015,'Mỗi ô dùng thang Y riêng, tuyến tính • median 7 lượt • thời gian gồm startup và ghi JSON • chỉ so sánh trong đúng dataset.',fontsize=11)
    fig.subplots_adjust(top=.93,bottom=.09,hspace=.52,wspace=.35)
    save(fig,'03-runtime-by-threads')

    selected=['d1_small','d2_large','d5_equal_size','d6_same_ends']
    fig,axes=plt.subplots(2,2,figsize=(15,10))
    for ax,dataset in zip(axes.flat,selected):
        amounts=[]
        for method in METHODS:
            samples=[json.loads(r['metrics']) for r in raw if r['method']==method and r['dataset']==dataset and r['threads']=='4']
            amounts.append(statistics.median(s.get('logical_bytes_read',s.get('bytes_read')) for s in samples)/1048576)
        bars=ax.barh(LABELS,amounts,color=COLORS,height=.55)
        ax.invert_yaxis()
        ax.set_xscale('log')
        ax.set_xlim(min(amounts)*.65,max(amounts)*2.7)
        for bar,value in zip(bars,amounts):
            ax.text(value*1.08,bar.get_y()+bar.get_height()/2,f'{value:,.2f}',va='center',fontsize=11)
        ax.set(title=dataset,xlabel='MiB đọc logic (thang logarit)')
        ax.grid(axis='x',alpha=.2)
        ax.set_axisbelow(True)
    fig.suptitle('Lượng dữ liệu đọc logic — yêu cầu 4 luồng',fontsize=19,y=.98)
    fig.text(.04,.025,'Tổng byte đọc bởi thuật toán / 1.048.576 • median 7 lượt • không phải I/O vật lý hoặc dung lượng file duy nhất\n'
             'Một byte có thể được đọc nhiều lần khi so sánh, lọc và xác minh; bỏ qua metadata và cache hệ điều hành.',fontsize=10)
    fig.subplots_adjust(top=.90,bottom=.14,left=.14,right=.97,hspace=.38,wspace=.5)
    save(fig,'04-logical-bytes')
    record={'source':str(root.resolve()),'measured_samples':len(raw),'configurations':len(summary),
            'repeats':metadata['repeats'],'files':saved,'summary_verified_against_raw':True}
    (output/'charts.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(record,ensure_ascii=False))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--benchmark',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    export(args.benchmark,args.output)
