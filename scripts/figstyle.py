"""Publication style for the M18 figure suite.

Figures are designed on a 155 mm canvas, matching their Word insertion width.
Consequently, matplotlib point sizes are also the printed point sizes.
"""
from __future__ import annotations
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

INK = '#1F2933'
MUTED = '#5F6B76'
GRID = '#E5E7EB'
PANEL = '#F7F9FC'
BASELINE = '#8C98A4'
BASELINE_LIGHT = '#D5DCE4'
PROPOSED = '#0F4D92'
PROPOSED_LIGHT = '#8FB3D9'
POSITIVE = '#2A9D8F'
POSITIVE_LIGHT = '#A8DADC'
ADVERSE = '#B64342'
ADVERSE_LIGHT = '#E9A6A1'
HIGHLIGHT = '#C9971C'
PURPLE = '#6A4C93'

plt.rcParams.update({
    'font.family': 'Arial',
    'font.size': 7.6,
    'axes.labelsize': 7.6,
    'axes.titlesize': 8.2,
    'legend.fontsize': 7.2,
    'xtick.labelsize': 7.2,
    'ytick.labelsize': 7.2,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'axes.linewidth': 0.7,
    'lines.linewidth': 1.3,
    'patch.linewidth': 0.7,
    'pdf.fonttype': 42,
    'ps.fonttype': 42,
    'svg.fonttype': 'none',
    'savefig.facecolor': 'white',
    'figure.facecolor': 'white',
})

# 155 mm / 25.4 = 6.102362 in. All M18 figures use this width.
PRINT_WIDTH_IN = 6.10


def save(fig, name, out: Path, dpi_png=1200, dpi_tiff=2400):
    out.mkdir(parents=True, exist_ok=True)
    # Tight bounding boxes retain every axis label, legend and panel annotation.
    # The physical canvas still matches the 155 mm insertion width closely.
    for ext, dpi in [('pdf', None), ('svg', None), ('png', dpi_png), ('tiff', dpi_tiff)]:
        kw = {'bbox_inches': 'tight', 'pad_inches': 0.04}
        if dpi:
            kw['dpi'] = dpi
        if ext == 'tiff':
            kw['pil_kwargs'] = {'compression': 'tiff_lzw'}
        path = out / f'{name}.{ext}'
        fig.savefig(path, **kw)
        if ext in ('png', 'tiff'):
            from PIL import Image
            import os
            temporary = path.with_name(path.stem + f'.rgb_tmp.{ext}')
            with Image.open(path) as image:
                rgba = image.convert('RGBA')
                background = Image.new('RGB', rgba.size, 'white')
                background.paste(rgba, mask=rgba.split()[-1])
                save_kw = {'dpi': (dpi, dpi)}
                if ext == 'tiff':
                    save_kw['compression'] = 'tiff_lzw'
                background.save(temporary, **save_kw)
            os.replace(temporary, path)
    plt.close(fig)


def panel(ax, label, x=-0.10, y=1.04, size=8.2):
    ax.text(x, y, label, transform=ax.transAxes, fontsize=size, fontweight='bold',
            color=INK, ha='left', va='bottom')


def card(ax, x, y, w, h, face=PANEL, edge='#DCE3EB', lw=0.8, radius=1.2):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f'round,pad=0.4,rounding_size={radius}',
                                facecolor=face, edgecolor=edge, linewidth=lw, zorder=1))


def arrow(ax, a, b, color=MUTED, lw=1.0, style='-|>', ms=8, z=5):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=style, mutation_scale=ms, color=color,
                                 linewidth=lw, zorder=z, shrinkA=1, shrinkB=1))


def chip(ax, x, y, text, color=INK, face='white', edge='#DCE3EB', size=7.2, pad=0.35):
    ax.text(x, y, text, ha='center', va='center', fontsize=size, color=color,
            bbox=dict(boxstyle=f'round,pad={pad}', facecolor=face, edgecolor=edge, linewidth=0.5),
            zorder=8)
