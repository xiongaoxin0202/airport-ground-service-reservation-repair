"""M21 quantitative figures with print-safe endpoint labels."""
from __future__ import annotations
import csv, json
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle, Patch
import figstyle as S

ROOT = Path(__file__).resolve().parents[1]
AN = json.loads((ROOT / "experiments_M20" / "analysis_M20.json").read_text(encoding="utf8"))
RESULTS = ROOT / "experiments_M20" / "results_M20"
OUT = ROOT / "03_图表" / "figures_M21"
OUT.mkdir(parents=True, exist_ok=True)

STATIC = S.BASELINE
REPAIR = S.PROPOSED


def _clean(ax, grid='x'):
    if grid == 'x':
        ax.grid(axis='x', color=S.GRID, lw=.55, zorder=0)
    elif grid == 'y':
        ax.grid(axis='y', color=S.GRID, lw=.55, zorder=0)
    elif grid == 'both':
        ax.grid(color=S.GRID, lw=.55, zorder=0)
    ax.tick_params(length=2.2, width=.6, color='#9AA5B1')


def fig4():
    o = AN['old']['summaries']
    methods = ['FIFO', 'EDD', 'CRITICAL', 'NEAREST', 'PORTFOLIO', 'RANDOM_INSERT',
               'BEAM_INSERT', 'BEAM_WIDTH_1', 'BEAM_WIDTH_8', 'REPAIR_FIFO']
    labels = {'FIFO': 'Static', 'EDD': 'EDD', 'CRITICAL': 'Critical',
              'NEAREST': 'Nearest', 'PORTFOLIO': 'Portfolio',
              'RANDOM_INSERT': 'Random', 'BEAM_INSERT': 'Beam 4',
              'BEAM_WIDTH_1': 'Beam 1', 'BEAM_WIDTH_8': 'Beam 8',
              'REPAIR_FIFO': 'Repaired'}
    methods = sorted(methods, key=lambda m: o[m]['JH_h6']['mean'])
    metrics = [('JH_h6', 'a  Horizon-penalized delay', 'J$_H$ at 6 h (min)'),
               ('completed_h6', 'b  Completed flights', 'flights (of 8)'),
               ('completed_mean_delay_h6', 'c  Completed-flight delay', 'mean delay of completed flights (min)')]
    fig, axs = plt.subplots(1, 3, figsize=(S.PRINT_WIDTH_IN, 3.00), sharey=True,
                            gridspec_kw={'width_ratios': [2.25, 1.35, 1.65], 'wspace': .10})
    y = np.arange(len(methods))
    for ax in axs:
        for i in range(len(methods)):
            if i % 2 == 0:
                ax.axhspan(i - .5, i + .5, color='#F7F9FC', zorder=0, lw=0)
    for k, (key, title, xlabel) in enumerate(metrics):
        ax = axs[k]
        for i, m in enumerate(methods):
            q = o[m][key]
            if m == 'REPAIR_FIFO':
                col, fill, ms, z = REPAIR, REPAIR, 4.6, 5
            elif m == 'FIFO':
                col, fill, ms, z = S.HIGHLIGHT, S.HIGHLIGHT, 4.6, 5
            else:
                col, fill, ms, z = S.BASELINE, 'white', 3.6, 4
            ax.plot([q['lo'], q['hi']], [i, i], color=col, lw=.85, alpha=.85,
                    solid_capstyle='round', zorder=z)
            ax.plot([q['mean']], [i], marker='o', ms=ms, mfc=fill, mec=col, mew=.9, zorder=z + 1)
        ax.set_title(title, loc='left', fontsize=8.2, pad=5)
        ax.set_xlabel(xlabel, fontsize=7.2, labelpad=2)
        _clean(ax)
    # value tags for the two compared policies
    tags = [('FIFO', 0, '{:.1f}'), ('REPAIR_FIFO', 0, '{:.1f}'),
            ('FIFO', 1, '{:.2f}'), ('REPAIR_FIFO', 1, '{:.2f}'),
            ('FIFO', 2, '{:.1f}'), ('REPAIR_FIFO', 2, '{:.1f}')]
    for m, k, fmt in tags:
        q = o[m][metrics[k][0]]
        col = REPAIR if m == 'REPAIR_FIFO' else S.HIGHLIGHT
        axs[k].text(q['hi'] + (0.4 if k == 0 else (0.03 if k == 1 else 0.4)), methods.index(m),
                    fmt.format(q['mean']), fontsize=7.2, color=col, va='center', ha='left')
    axs[0].set_yticks(y); axs[0].set_yticklabels([labels[m] for m in methods], fontsize=7.2)
    axs[0].set_ylim(len(methods) - .4, -.6)
    axs[0].set_xlim(157, 220)
    axs[1].set_xlim(5.0, 7.85)
    axs[2].set_xlim(152, 179)
    handles = [Line2D([], [], marker='o', ls='', ms=4.2, mfc=S.HIGHLIGHT, mec=S.HIGHLIGHT,
                      label='Static'),
               Line2D([], [], marker='o', ls='', ms=4.2, mfc=REPAIR, mec=REPAIR,
                      label='Repaired'),
               Line2D([], [], marker='o', ls='', ms=3.6, mfc='white', mec=S.BASELINE,
                      label='Other dispatch policies')]
    fig.legend(handles=handles, ncol=3, frameon=False, loc='lower center',
               bbox_to_anchor=(.5, .005), fontsize=7.2, handletextpad=.3, columnspacing=1.9)
    fig.subplots_adjust(left=.09, right=.985, top=.86, bottom=.23)
    S.save(fig, 'Fig4_Ten_Methods', OUT)


def fig5():
    h = AN['old']['horizon']
    hs = [('h3', 3), ('h4', 4), ('h6', 6)]
    fig, axs = plt.subplots(1, 2, figsize=(S.PRINT_WIDTH_IN, 2.45),
                            gridspec_kw={'width_ratios': [1, 1.12], 'wspace': .26})
    ax = axs[0]
    xs = [x[1] for x in hs]
    vals = [h[k]['pair_JH']['mean'] for k, _ in hs]
    los = [h[k]['pair_JH']['mean'] - h[k]['pair_JH']['lo'] for k, _ in hs]
    his = [h[k]['pair_JH']['hi'] - h[k]['pair_JH']['mean'] for k, _ in hs]
    ax.plot(xs, vals, color=REPAIR, lw=1.1, zorder=3)
    ax.errorbar(xs, vals, yerr=[los, his], fmt='o', ms=4.6, color=REPAIR,
                capsize=2, elinewidth=.8, zorder=4)
    h8 = AN['horizon8_continuation']['pair_h8_JH']
    ax.errorbar([8], [h8['mean']], yerr=[[h8['mean'] - h8['lo']], [h8['hi'] - h8['mean']]],
                fmt='o', ms=4.6, mfc='white', mec=REPAIR, mew=1.0, ecolor=REPAIR,
                capsize=2, elinewidth=.8, zorder=4)
    ax.axhline(0, color=S.BASELINE, lw=.7, ls=(0, (3, 2)))
    for x, v in zip(xs, vals):
        ax.annotate(f'−{abs(v):.1f}', xy=(x, v), xytext=(0, 8), textcoords='offset points',
                    fontsize=7.2, color=REPAIR, ha='center', va='bottom', zorder=7,
                    bbox=dict(facecolor='white', edgecolor='none', pad=.25))
    ax.annotate(f"−{abs(h8['mean']):.1f}", xy=(8, h8['mean']), xytext=(0, 8),
                textcoords='offset points', fontsize=7.2, color=REPAIR,
                ha='center', va='bottom', zorder=7,
                bbox=dict(facecolor='white', edgecolor='none', pad=.25))
    ax.set_xticks([3, 4, 6, 8])
    ax.set_xlim(2.5, 8.8); ax.set_ylim(-40, 2)
    ax.set_xticklabels(['3', '4', '6', '8*'])
    ax.set_xlabel('Observation horizon (h)', fontsize=7.2)
    ax.set_ylabel('Repaired minus static J$_H$ (min)', fontsize=7.2)
    ax.set_title('a  Paired benefit by horizon', loc='left', fontsize=8.2, pad=5)
    _clean(ax, 'y')
    ax.text(0.5, -0.32, '* fixed-input 8 h continuation', transform=ax.transAxes,
            fontsize=7.0, color=S.MUTED, ha='center', va='top')
    ax = axs[1]
    d = AN['old']['decomposition']
    comp = [d[0]['completed_component'], d[1]['completed_component']]
    cens = [d[0]['censor_component'], d[1]['censor_component']]
    x = np.array([0, 1])
    ax.bar(x, comp, width=.5, color=S.POSITIVE, edgecolor='none', label='Completed-flight component', zorder=3)
    ax.bar(x, cens, bottom=comp, width=.5, color='#DCC9A6', edgecolor='none',
           label='Censoring component', zorder=3)
    for i in range(2):
        ax.text(i, comp[i] / 2, f'{comp[i]:.2f}', ha='center', va='center',
                fontsize=7.2, color='white', fontweight='bold')
        ax.text(i, comp[i] + cens[i] / 2, f'{cens[i]:.2f}', ha='center', va='center',
                fontsize=7.2, color=S.INK)
        ax.text(i, comp[i] + cens[i] + 5, f'{comp[i] + cens[i]:.2f}', ha='center',
                fontsize=7.2, color=S.INK, fontweight='bold')
    ax.annotate('', xy=(1.34, comp[1] + cens[1]), xytext=(1.34, comp[0] + cens[0]),
                arrowprops=dict(arrowstyle='<|-|>', color=S.MUTED, lw=.6, mutation_scale=6,
                                shrinkA=0, shrinkB=0))
    ax.text(1.38, (comp[0] + cens[0] + comp[1] + cens[1]) / 2, '−25.4', fontsize=7.2, color=S.MUTED, va='center')
    ax.set_xticks(x); ax.set_xticklabels(['Static\nFIFO', 'Repaired\nFIFO'], fontsize=7.2)
    ax.set_xlim(-.55, 1.55); ax.set_ylim(0, 222)
    ax.set_ylabel('Contribution to J$_H$ (min)', fontsize=7.2)
    ax.set_title('b  Six-hour decomposition', loc='left', fontsize=8.2, pad=5)
    ax.legend(frameon=False, fontsize=7.2, loc='upper center', bbox_to_anchor=(.5, -.24),
              ncol=2, handlelength=1.0, handletextpad=.35, labelspacing=.2)
    _clean(ax, 'y')
    fig.subplots_adjust(left=.10, right=.985, top=.84, bottom=.36)
    S.save(fig, 'Fig5_Horizon_Decomposition', OUT)


def fig6():
    lv = AN['slack']['levels']
    s = [x['slack'] for x in lv]
    fig, axs = plt.subplots(1, 2, figsize=(S.PRINT_WIDTH_IN, 2.45), gridspec_kw={'wspace': .26})
    specs = [('JH', 'J$_H$ at 6 h (min)', 'a  Reserved slack and delay', (154, 201)),
             ('completed', 'Completed flights (of 8)', 'b  Reserved slack and completion', (5.8, 7.9))]
    for k, (metric, ylabel, title, ylim) in enumerate(specs):
        ax = axs[k]
        for key, col, lab in [('static', STATIC, 'Static'), ('repair', REPAIR, 'Repaired')]:
            m = np.array([x[key][metric]['mean'] for x in lv])
            lo = np.array([x[key][metric]['lo'] for x in lv])
            hi = np.array([x[key][metric]['hi'] for x in lv])
            ax.fill_between(s, lo, hi, color=col, alpha=.13, lw=0, zorder=2)
            ax.plot(s, m, color=col, lw=1.5, zorder=4,
                    marker='o', ms=3.4, mfc='white', mew=.9)
            pass
        ax.axvline(1.0, color=S.BASELINE, lw=.6, ls=(0, (2, 2)))
        ax.axvline(1.7, color=S.HIGHLIGHT, lw=.7, ls=(0, (2, 2)))
        ax.text(1.0, ylim[1] - 1.2, 'nominal', fontsize=7.2, color=S.MUTED,
                va='top', ha='center')
        ax.text(1.7, ylim[1] - 1.2, 'published', fontsize=7.2,
                color=S.HIGHLIGHT, va='top', ha='center')
        ax.set_xlim(-.04, 2.30); ax.set_ylim(*ylim)
        ax.set_xticks([0, 1.0, 1.2, 1.4, 1.7])
        ax.set_xticklabels(['0', '1.0', '1.2', '1.4', '1.7'], fontsize=7.2)
        ax.set_xticks([1.1, 1.3, 1.5], minor=True)
        ax.tick_params(axis='x', which='minor', length=1.8, color='#9AA5B1')
        ax.set_xlabel('Reservation multiplier (× nominal work)', fontsize=7.2)
        ax.set_ylabel(ylabel, fontsize=7.2)
        ax.set_title(title, loc='left', fontsize=8.2, pad=5)
        _clean(ax, 'y')
    pub = next(x for x in lv if abs(x['slack'] - 1.7) < 1e-9)
    ax.text(1.73, pub['static']['JH']['mean'] + .6, f"{pub['static']['JH']['mean']:.2f}",
            color=STATIC, fontsize=7.2, ha='left', va='bottom')
    axs[0].text(1.73, pub['repair']['JH']['mean'] - .6, f"{pub['repair']['JH']['mean']:.2f}",
            color=REPAIR, fontsize=7.2, ha='left', va='top')
    axs[1].text(1.73, pub['repair']['completed']['mean'] + .04, f"{pub['repair']['completed']['mean']:.2f}",
                color=REPAIR, fontsize=7.2, ha='left', va='bottom')
    axs[1].text(1.73, pub['static']['completed']['mean'] - .04, f"{pub['static']['completed']['mean']:.2f}",
                color=STATIC, fontsize=7.2, ha='left', va='top')
    fig.subplots_adjust(left=.10, right=.985, top=.84, bottom=.22)
    S.save(fig, 'Fig6_Slack_Sweep', OUT)


def fig7():
    o = AN['old']['primary']
    ex = AN['exogenous']['pair_JH']; ex_c = AN['exogenous']['pair_completed']
    lv = {x['slack']: x for x in AN['slack']['levels']}
    items = [('Original, 6 h', o['JH_h6'], o['completed_h6'], S.HIGHLIGHT),
             ('Exogenous key', ex, ex_c, REPAIR),
             ('Slack 1.7', lv[1.7]['pair_JH'], lv[1.7]['pair_completed'], REPAIR),
             ('Slack 1.2', lv[1.2]['pair_JH'], lv[1.2]['pair_completed'], REPAIR)]
    fig, axs = plt.subplots(1, 3, figsize=(S.PRINT_WIDTH_IN, 2.45),
                            gridspec_kw={'width_ratios': [1.65, 1.25, 1.15], 'wspace': .38})
    for i, (lab, p, pc, col) in enumerate(items):
        axs[0].plot([p['lo'], p['hi']], [i, i], color=col, lw=.9, zorder=3)
        axs[0].plot([p['mean']], [i], 'o', ms=4.4, mfc=col, mec=col, zorder=4)
        axs[1].plot([pc['lo'], pc['hi']], [i, i], color=col, lw=.9, zorder=3)
        axs[1].plot([pc['mean']], [i], 'o', ms=4.4, mfc=col, mec=col, zorder=4)
        axs[0].text(p['hi'] + .5, i, f"−{abs(p['mean']):.1f}", fontsize=7.2, color=col, va='center')
        axs[1].text(pc['hi'] + .03, i, f"{pc['mean']:.2f}", fontsize=7.2, color=col, va='center')
    for ax in axs[:2]:
        ax.axvline(0, color=S.BASELINE, lw=.7, ls=(0, (3, 2)))
        ax.set_yticks(range(4)); ax.invert_yaxis(); _clean(ax, 'x')
        ax.set_ylim(3.55, -.55)
    axs[0].set_yticklabels([x[0] for x in items], fontsize=7.2)
    axs[0].set_xlim(-42, 4); axs[1].set_xlim(-.15, 1.85)
    axs[0].set_xlabel('Repaired minus static J$_H$ (min)', fontsize=7.2)
    axs[1].set_xlabel('Completion difference (flights)', fontsize=7.2)
    axs[0].set_title('a  Delay contrast', loc='left', fontsize=8.2, pad=5)
    axs[1].set_title('b  Throughput contrast', loc='left', fontsize=8.2, pad=5)
    axs[1].set_yticklabels([])
    # distance efficiency dumbbell
    ax = axs[2]
    d = AN['old']['summaries']
    a = d['FIFO']['dist_m']['mean'] / 1000 / d['FIFO']['completed_h6']['mean']
    b = d['REPAIR_FIFO']['dist_m']['mean'] / 1000 / d['REPAIR_FIFO']['completed_h6']['mean']
    dist_a = d['FIFO']['dist_m']['mean'] / 1000
    dist_b = d['REPAIR_FIFO']['dist_m']['mean'] / 1000
    drop = (a - b) / a * 100
    ax.plot([a, b], [.62, .38], color=S.BASELINE, lw=.9, zorder=2)
    ax.annotate('', xy=(b, .38), xytext=(a, .62),
                arrowprops=dict(arrowstyle='-|>', color=S.MUTED, lw=.6,
                                mutation_scale=6, shrinkA=2, shrinkB=2))
    ax.plot([a], [.62], 'o', ms=4.6, mfc=S.HIGHLIGHT, mec=S.HIGHLIGHT, zorder=4)
    ax.plot([b], [.38], 'o', ms=4.6, mfc=REPAIR, mec=REPAIR, zorder=4)
    ax.text(a, .69, f'{a:.2f}', color=S.HIGHLIGHT, fontsize=7.2, ha='center')
    ax.text(b, .31, f'{b:.2f}', color=REPAIR, fontsize=7.2, ha='center')
    ax.text(8.16, .84, f'−{a - b:.2f} km\n(−{drop:.1f}%)', color=S.INK, fontsize=7.2,
            ha='center', va='top')
    ax.set_xlim(7.35, 9.35); ax.set_ylim(.12, .90)
    ax.set_yticks([]); ax.set_xticks([7.5, 8.0, 8.5, 9.0])
    ax.set_xlabel('km per completed flight', fontsize=7.2)
    ax.set_title('c  Distance efficiency', loc='left', fontsize=8.2, pad=5)
    _clean(ax, 'x')
    S.save(fig, 'Fig7_Paired_Effects', OUT)


def _kpi():
    rows = list(csv.DictReader((ROOT / "experiments_M20" / "process_kpis.csv").open(encoding="utf8")))
    data = {}
    for r in rows:
        data.setdefault((r['method'], r['metric']), []).append(
            (float(r['time_seconds']) / 3600,
             float(r['mean']), float(r['lower95']), float(r['upper95'])))
    return {k: np.array(v) for k, v in data.items()}


def fig8():
    d = _kpi()
    metrics = [('completed_flights', 'a  Completed flights', 'flights'),
               ('completed_tasks', 'b  Completed service tasks', 'tasks'),
               ('unfinished_arrived_tasks', 'c  Unfinished arrived tasks', 'tasks')]
    fig, axs = plt.subplots(1, 3, figsize=(S.PRINT_WIDTH_IN, 2.35), sharex=True,
                            gridspec_kw={'wspace': .22})
    for k, (metric, title, ylabel) in enumerate(metrics):
        ax = axs[k]
        curves = {}
        for m, col, lab in [('FIFO', STATIC, 'Static'), ('REPAIR_FIFO', REPAIR, 'Repaired')]:
            arr = np.array(d[(m, metric)])
            t, mean, lo, hi = arr[:, 0], arr[:, 1], arr[:, 2], arr[:, 3]
            curves[m] = (t, mean)
            ax.fill_between(t, lo, hi, step='post', color=col, alpha=.13, lw=0)
            ax.step(t, mean, where='post', color=col, lw=1.25, label=lab, zorder=4)
        if metric != 'unfinished_arrived_tasks':
            ax.fill_between(curves['FIFO'][0], curves['FIFO'][1], curves['REPAIR_FIFO'][1],
                            where=curves['REPAIR_FIFO'][1] > curves['FIFO'][1],
                            step='post', color=S.PROPOSED, alpha=.10, lw=0)
        else:
            ax.fill_between(curves['FIFO'][0], curves['FIFO'][1], curves['REPAIR_FIFO'][1],
                            step='post', color=S.PROPOSED, alpha=.10, lw=0)
        end_static = curves['FIFO'][1][-1]
        end_repair = curves['REPAIR_FIFO'][1][-1]
        ymin, ymax = ax.get_ylim()
        separation = .09 * (ymax - ymin)
        adjust = abs(end_repair - end_static) < separation
        label_static = end_static + .5 * separation if adjust else end_static
        label_repair = end_repair - .5 * separation if adjust else end_repair
        label_static = min(label_static, ymax - .04 * (ymax - ymin))
        label_repair = max(label_repair, ymin + .04 * (ymax - ymin))
        for m, col, value, label_y in [('FIFO', STATIC, end_static, label_static),
                                       ('REPAIR_FIFO', REPAIR, end_repair, label_repair)]:
            ax.plot([6], [value], 'o', ms=3.4, mfc=col, mec='white', mew=.5, zorder=5)
            arrow = dict(arrowstyle='-', color=col, lw=.45, shrinkA=1, shrinkB=2) if adjust else None
            ax.annotate(f'{value:.2f}', xy=(6, value), xytext=(6.20, label_y),
                        color=col, fontsize=7.2, va='center', ha='left', zorder=6,
                        bbox=dict(facecolor='white', edgecolor='none', pad=.35),
                        arrowprops=arrow)
        ax.set_xlim(0, 6.95); ax.set_xticks([0, 1, 2, 3, 4, 5, 6])
        ax.set_xlabel('Simulation time (h)', fontsize=7.2)
        ax.set_ylabel(ylabel, fontsize=7.2)
        ax.set_title(title, loc='left', fontsize=8.2, pad=5)
        _clean(ax, 'y')
    axs[0].legend(frameon=False, loc='lower right', bbox_to_anchor=(.985, .02), fontsize=7.2, handlelength=1.2)
    fig.subplots_adjust(left=.075, right=.985, top=.84, bottom=.22)
    S.save(fig, 'Fig8_Process_Outcomes', OUT)


def fig9():
    d = _kpi()
    metrics = [('committed_gse_percent', 'a  Committed GSE', 'fleet committed (%)'),
               ('in_service_gse_percent', 'b  In-service GSE', 'fleet in service (%)'),
               ('advanced_return_vehicle_hours', 'c  Recovered vehicle-hours', 'vehicle-hours')]
    fig, axs = plt.subplots(1, 3, figsize=(S.PRINT_WIDTH_IN, 2.35), sharex=True,
                            gridspec_kw={'wspace': .26})
    for k, (metric, title, ylabel) in enumerate(metrics):
        ax = axs[k]
        ends = {}
        for m, col in [('FIFO', STATIC), ('REPAIR_FIFO', REPAIR)]:
            arr = np.array(d[(m, metric)])
            t, mean, lo, hi = arr[:, 0], arr[:, 1], arr[:, 2], arr[:, 3]
            ax.fill_between(t, lo, hi, step='post', color=col, alpha=.13, lw=0)
            ax.step(t, mean, where='post', color=col, lw=(.8 if metric == 'in_service_gse_percent' else 1.25), zorder=4,
                    label=('Static' if m == 'FIFO' else 'Repaired'))
            ends[m] = mean[-1]
            ax.plot([6], [mean[-1]], 'o', ms=3.4, mfc=col, mec='white', mew=.5, zorder=5)
            ymin, ymax = ax.get_ylim()
            above = mean[-1] >= .5 * (ymin + ymax)
            ax.annotate(f'{mean[-1]:.2f}', xy=(6, mean[-1]), xytext=(-8, 6 if above else -6),
                        textcoords='offset points', color=col, fontsize=7.2,
                        va='bottom' if above else 'top', ha='right', zorder=6,
                        bbox=dict(facecolor='white', edgecolor='none', pad=.3),
                        arrowprops=dict(arrowstyle='-', color=col, lw=.4, shrinkA=1, shrinkB=2))
        if metric == 'advanced_return_vehicle_hours':
            ax.fill_between(np.array(d[('FIFO', metric)])[:, 0],
                            np.array(d[('FIFO', metric)])[:, 1],
                            np.array(d[('REPAIR_FIFO', metric)])[:, 1],
                            step='post', color=S.PROPOSED, alpha=.10, lw=0)
        ax.set_xlim(0, 6.7); ax.set_xticks([0, 1, 2, 3, 4, 5, 6])
        ax.set_xlabel('Simulation time (h)', fontsize=7.2)
        ax.set_ylabel(ylabel, fontsize=7.2)
        ax.set_title(title, loc='left', fontsize=8.2, pad=5)
        _clean(ax, 'y')
    axs[0].legend(frameon=False, loc='upper right', fontsize=7.2, handlelength=1.2)
    fig.subplots_adjust(left=.075, right=.985, top=.84, bottom=.22)
    S.save(fig, 'Fig9_Resource_Dynamics', OUT)


def fig10():
    c = json.loads((RESULTS / 'layer_benchmark_results.json').read_text(encoding='utf8'))
    s = c['summaries']
    modes = ['M10_SCALAR', 'BATCH_1', 'BATCH_THREADS_2', 'BATCH_THREADS_4', 'BATCH_THREADS_8']
    labels = ['Scalar', 'Batch 1 thread', '2 threads', '4 threads', '8 threads']
    med = np.array([s[m]['median_seconds'] for m in modes])
    lo = np.array([s[m]['minimum_seconds'] for m in modes])
    hi = np.array([s[m]['maximum_seconds'] for m in modes])
    fig, axs = plt.subplots(1, 3, figsize=(S.PRINT_WIDTH_IN, 2.45),
                            gridspec_kw={'width_ratios': [1.55, 1.0, 1.15], 'wspace': .42})
    fig.subplots_adjust(left=.12, right=.98, top=.88, bottom=.20)
    ax = axs[0]
    y = np.arange(5)
    cols = [S.HIGHLIGHT] + ['#6F9AC5', '#4E81B5', '#2E6398', S.PROPOSED]
    ax.barh(y, med, color=cols, height=.58, zorder=3)
    ax.errorbar(med, y, xerr=[med - lo, hi - med], fmt='none', ecolor=S.INK,
                capsize=2, lw=.6, zorder=4)
    for i, m in enumerate(hi):
        ax.text(m + .8, i, f'{med[i]:.1f}', va='center', fontsize=7.2, color=S.INK)
    ax.set_yticks(y); ax.set_yticklabels(labels, fontsize=7.2)
    ax.invert_yaxis(); ax.set_xlim(0, 57)
    ax.set_xlabel('Wall time (s)', fontsize=7.2)
    ax.set_title('a  Same-work compilation', loc='left', fontsize=8.2, pad=5)
    _clean(ax, 'x')
    ax.text(.98, .95, '312/312 hashes equal', transform=ax.transAxes,
            fontsize=7.2, color=S.POSITIVE, ha='right', va='top',
            bbox=dict(boxstyle='round,pad=.25', facecolor='white', edgecolor='#CFE3DA', lw=.4))
    # efficiency
    ax = axs[1]
    threads = [1, 2, 4, 8]
    eff = [1.0,
           s['BATCH_THREADS_2']['median_paired_speedup_vs_batch_1'] / 2,
           s['BATCH_THREADS_4']['median_paired_speedup_vs_batch_1'] / 4,
           s['BATCH_THREADS_8']['median_paired_speedup_vs_batch_1'] / 8]
    ax.axhline(1, color=S.BASELINE, lw=.7, ls=(0, (3, 2)))
    ax.plot(threads, eff, color=REPAIR, lw=1.1, marker='o', ms=3.6, mfc='white', mew=.9, zorder=4)
    for t, e in zip(threads[1:], eff[1:]):
        ax.text(t + .14, e - .020, f'{e*100:.1f}%', fontsize=7.2, color=REPAIR, ha='left', va='top')
    ax.set_xticks(threads); ax.set_xlim(.6, 8.7); ax.set_ylim(.78, 1.035)
    ax.set_xlabel('Threads', fontsize=7.2); ax.set_ylabel('Parallel efficiency', fontsize=7.2)
    ax.set_title('b  Efficiency', loc='left', fontsize=8.2, pad=5)
    _clean(ax, 'y')
    # stage share
    ax = axs[2]
    stage = json.loads((RESULTS / 'compiler_layer_stage_report.json').read_text(encoding='utf8'))['stage_share']
    order = [('union', 'Union', S.PROPOSED),
             ('validity', 'Validity', S.POSITIVE),
             ('polygons', 'Polygons', S.HIGHLIGHT),
             ('clip', 'Clip', S.PURPLE),
             ('area_filter', 'Other', '#C9D2DB'),
             ('screen', 'Other', '#C9D2DB'),
             ('classify', 'Other', '#C9D2DB')]
    agg = {}
    for k, lab, col in order:
        if lab not in agg:
            agg[lab] = [0.0, col]
        agg[lab][0] += stage[k] * 100
    agg['Other'] = [100 - sum(agg[k][0] for k in ['Union', 'Validity', 'Polygons', 'Clip']), '#C9D2DB']
    names = ['Union', 'Validity', 'Polygons', 'Clip', 'Other']
    vals = [agg[k][0] for k in names]
    cols = [agg[k][1] for k in names]
    yy = np.arange(len(names))
    ax.barh(yy, vals, color=cols, height=.58, zorder=3)
    for i, v in enumerate(vals):
        ax.text(v + 1.2, i, f'{v:.1f}', va='center', fontsize=7.2, color=S.INK)
    ax.set_yticks(yy); ax.set_yticklabels(['Union', 'Validity', 'Polygons',
                                           'Clip', 'Other'], fontsize=7.2)
    ax.invert_yaxis(); ax.set_xlim(0, 104); ax.set_xticks([0, 50, 100])
    ax.set_xlabel('Share of batched time (%)', fontsize=7.2)
    ax.set_title('c  Stage attribution', loc='left', fontsize=8.2, pad=5)
    _clean(ax, 'x')
    ax.text(.98, .06, '2 stages: 96.3%', transform=ax.transAxes, fontsize=7.2,
            color=S.MUTED, ha='right', va='bottom')
    S.save(fig, 'Fig10_Compiler', OUT)


def fig6_m20():
    lv = AN['slack_policy_bound']
    levels = [x['level'] for x in lv]
    fig, axs = plt.subplots(1, 2, figsize=(S.PRINT_WIDTH_IN, 2.45), gridspec_kw={'wspace': .26})
    specs = [('JH', 'J$_H$ at 6 h (min)', 'a  Policy-known bound and delay'),
             ('completed', 'Completed flights (of 8)', 'b  Policy-known bound and completion')]
    for k, (metric, ylabel, title) in enumerate(specs):
        ax = axs[k]
        lows, highs = [], []
        for prefix, col in [('static', STATIC), ('repair', REPAIR)]:
            key = prefix + '_' + metric
            means = np.array([x[key]['mean'] for x in lv])
            lo = np.array([x[key]['lo'] for x in lv])
            hi = np.array([x[key]['hi'] for x in lv])
            ax.fill_between(levels, lo, hi, color=col, alpha=.13, lw=0, zorder=2)
            ax.plot(levels, means, color=col, lw=1.5, zorder=4,
                    marker='o', ms=3.4, mfc='white', mew=.9)
            lows.extend(lo); highs.extend(hi)
        ax.axvline(1.0, color=S.BASELINE, lw=.6, ls=(0, (2, 2)))
        ax.axvline(1.7, color=S.HIGHLIGHT, lw=.7, ls=(0, (2, 2)))
        span = max(highs) - min(lows)
        top = max(highs) + .10 * span
        ax.text(1.0, top, 'nominal', fontsize=7.2, color=S.MUTED,
                va='top', ha='center')
        ax.text(1.7, top, 'retained', fontsize=7.2,
                color=S.HIGHLIGHT, va='top', ha='center')
        ax.set_xlim(.96, 1.86); ax.set_ylim(min(lows) - .06 * span, top + .04 * span)
        ax.set_xticks([1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.7])
        ax.set_xticklabels(['1.0', '1.1', '1.2', '1.3', '1.4', '1.5', '1.7'], fontsize=7.2)
        ax.set_xlabel('Policy-known bound multiplier λ (work cap = bound)', fontsize=7.2)
        ax.set_ylabel(ylabel, fontsize=7.2)
        ax.set_title(title, loc='left', fontsize=8.2, pad=5)
        _clean(ax, 'y')
    pub = next(x for x in lv if abs(x['level'] - 1.7) < 1e-9)
    label_box = dict(facecolor='white', edgecolor='none', pad=.35)
    axs[0].text(1.725, pub['static_JH']['mean'], f"{pub['static_JH']['mean']:.2f}",
                color=STATIC, fontsize=7.2, ha='left', va='center', bbox=label_box, zorder=6)
    axs[0].text(1.725, pub['repair_JH']['mean'], f"{pub['repair_JH']['mean']:.2f}",
                color=REPAIR, fontsize=7.2, ha='left', va='center', bbox=label_box, zorder=6)
    axs[1].text(1.725, pub['repair_completed']['mean'], f"{pub['repair_completed']['mean']:.2f}",
                color=REPAIR, fontsize=7.2, ha='left', va='center', bbox=label_box, zorder=6)
    axs[1].text(1.725, pub['static_completed']['mean'], f"{pub['static_completed']['mean']:.2f}",
                color=STATIC, fontsize=7.2, ha='left', va='center', bbox=label_box, zorder=6)
    fig.subplots_adjust(left=.12, right=.985, top=.84, bottom=.22)
    S.save(fig, 'Fig6_Policy_Bound', OUT)


def fig7_m20():
    primary = AN['old']['primary']
    exogenous = AN['exogenous_longest_path']
    transfer = AN['transfer']
    items = [
        ('Retained FIFO', primary['JH_h6'], primary['completed_h6'], S.HIGHLIGHT),
        ('Longest-path key', exogenous['pair_JH'], exogenous['pair_completed'], REPAIR),
        ('Transfer EDD', transfer['EDD']['pair_JH'], transfer['EDD']['pair_completed'], REPAIR),
        ('Transfer nearest', transfer['NEAREST']['pair_JH'], transfer['NEAREST']['pair_completed'], REPAIR),
    ]
    fig, axs = plt.subplots(1, 3, figsize=(S.PRINT_WIDTH_IN, 2.45),
                            gridspec_kw={'width_ratios': [1.65, 1.25, 1.15], 'wspace': .38})
    for i, (label, delay, completion, color) in enumerate(items):
        axs[0].plot([delay['lo'], delay['hi']], [i, i], color=color, lw=.9, zorder=3)
        axs[0].plot([delay['mean']], [i], 'o', ms=4.4, mfc=color, mec=color, zorder=4)
        axs[1].plot([completion['lo'], completion['hi']], [i, i], color=color, lw=.9, zorder=3)
        axs[1].plot([completion['mean']], [i], 'o', ms=4.4, mfc=color, mec=color, zorder=4)
        axs[0].text(delay['hi'] + .5, i, f"−{abs(delay['mean']):.1f}", fontsize=7.2, color=color, va='center')
        axs[1].text(completion['hi'] + .03, i, f"{completion['mean']:.2f}", fontsize=7.2, color=color, va='center')
    for ax in axs[:2]:
        ax.axvline(0, color=S.BASELINE, lw=.7, ls=(0, (3, 2)))
        ax.set_yticks(range(len(items))); ax.invert_yaxis(); _clean(ax, 'x')
        ax.set_ylim(len(items) - .45, -.55)
    axs[0].set_yticklabels([item[0] for item in items], fontsize=7.2)
    axs[0].set_xlim(-42, 4); axs[1].set_xlim(-.15, 1.85)
    axs[0].set_xlabel('Repaired minus static J$_H$ (min)', fontsize=7.2)
    axs[1].set_xlabel('Completion difference (flights)', fontsize=7.2)
    axs[0].set_title('a  Delay contrast', loc='left', fontsize=8.2, pad=5)
    axs[1].set_title('b  Throughput contrast', loc='left', fontsize=8.2, pad=5)
    axs[1].set_yticklabels([])
    ax = axs[2]
    summaries = AN['old']['summaries']
    a = summaries['FIFO']['dist_m']['mean'] / 1000 / summaries['FIFO']['completed_h6']['mean']
    b = summaries['REPAIR_FIFO']['dist_m']['mean'] / 1000 / summaries['REPAIR_FIFO']['completed_h6']['mean']
    drop = (a - b) / a * 100
    ax.plot([a, b], [.62, .38], color=S.BASELINE, lw=.9, zorder=2)
    ax.annotate('', xy=(b, .38), xytext=(a, .62),
                arrowprops=dict(arrowstyle='-|>', color=S.MUTED, lw=.6,
                                mutation_scale=6, shrinkA=2, shrinkB=2))
    ax.plot([a], [.62], 'o', ms=4.6, mfc=S.HIGHLIGHT, mec=S.HIGHLIGHT, zorder=4)
    ax.plot([b], [.38], 'o', ms=4.6, mfc=REPAIR, mec=REPAIR, zorder=4)
    ax.text(a, .69, f'{a:.2f}', color=S.HIGHLIGHT, fontsize=7.2, ha='center')
    ax.text(b, .31, f'{b:.2f}', color=REPAIR, fontsize=7.2, ha='center')
    ax.text(8.16, .84, f'−{a - b:.2f} km\n(−{drop:.1f}%)', color=S.INK, fontsize=7.2,
            ha='center', va='top')
    ax.set_xlim(7.35, 9.35); ax.set_ylim(.12, .90)
    ax.set_yticks([]); ax.set_xticks([7.5, 8.0, 8.5, 9.0])
    ax.set_xlabel('km per completed flight', fontsize=7.2)
    ax.set_title('c  Distance per completion', loc='left', fontsize=8.2, pad=5)
    _clean(ax, 'x')
    fig.subplots_adjust(left=.12, right=.985, top=.84, bottom=.22)
    S.save(fig, 'Fig7_Paired_Effects', OUT)


if __name__ == '__main__':
    fig4(); fig5(); fig6_m20(); fig7_m20(); fig8(); fig9()
    print('data figures done')
