# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Class summaries from the validated polygon statistics, without new dependencies."""
from .export_names import filename as export_name
from .language import tr as _t, decimal
import csv
import math
from html import escape
from pathlib import Path
from .height_classes import COLORS, LABELS

FIELDS = ('classe_id','hauteur','nb_polygones','nb_pixels','surf_m2','surf_ha',
          'pct_pixels_valides','pct_surface_valide','h_min','h_max','h_moy','h_std')


def summarize(features):
    # Merge population moments using the parallel variance formula; no averaging
    # polygon means or standard deviations without their pixel weights.
    bins = [dict(n=0, p=0, area=0., mean=0., m2=0., lo=None, hi=None) for _ in LABELS]
    for f in features:
        k, n = int(f['classe_id']), int(f['nb_pixels'])
        area, lo, hi, mean, sd = (float(f[x]) for x in ('surf_m2','h_min','h_max','h_moy','h_std'))
        if not 1 <= k <= len(bins) or n <= 0 or area <= 0 or sd < 0 or lo > hi or not all(math.isfinite(v) for v in (area,lo,hi,mean,sd)):
            raise RuntimeError(_t('gt218'))
        b = bins[k-1]; old = b['n']; total = old+n; delta = mean-b['mean']
        b['m2'] += n*sd**2 + delta**2 * old*n/total
        b['mean'] += delta*n/total
        b['n']=total; b['p']+=1; b['area']+=area
        b['lo']=lo if b['lo'] is None else min(b['lo'],lo)
        b['hi']=hi if b['hi'] is None else max(b['hi'],hi)
    n_total = sum(b['n'] for b in bins); area_total = math.fsum(b['area'] for b in bins)
    if not n_total or not area_total:
        raise RuntimeError(_t('gt225'))
    return [dict(zip(FIELDS,(i,label,b['p'],b['n'],b['area'],b['area']/10000,
              100*b['n']/n_total,100*b['area']/area_total,b['lo'],b['hi'],
              b['mean'] if b['n'] else None, math.sqrt(max(0,b['m2']/b['n'])) if b['n'] else None)))
            for i,(label,b) in enumerate(zip(LABELS,bins),1)]


def write_reports(features, folder):
    rows=summarize(features); folder=Path(folder)
    csv_path=folder/export_name('heights', '.csv'); html_path=folder/export_name('heights', '.html')
    temps=[p.with_suffix(p.suffix+'.tmp') for p in (csv_path,html_path)]
    def display(x):
        if x is None: return '—'
        if isinstance(x,int): return f'{x:,}'.replace(',','\u202f')
        if isinstance(x,float): return decimal(f'{x:,.2f}'.replace(',','\u202f'))
        return escape(str(x))
    headings=(_t('gt229'),_t('gt230'),'Pixels',_t('gt232'),'% pixels',_t('gt234'),'Min (m)','Max (m)',_t('gt237'),_t('gt238'))
    keys=('hauteur','nb_polygones','nb_pixels','surf_ha','pct_pixels_valides','pct_surface_valide','h_min','h_max','h_moy','h_std')
    tr=''.join('<tr>'+''.join('<td>'+display(r[k])+'</td>' for k in keys)+'</tr>' for r in rows)
    bars=''.join(f'<div class="barrow"><span>{escape(r["hauteur"])}</span><div class="track"><div class="bar" style="width:{r["pct_surface_valide"]:.8f}%;background:{color}"></div></div><strong>{display(r["pct_surface_valide"])} %</strong></div>' for r,color in zip(rows,COLORS))
    px_bars=''.join(f'<div class="barrow"><span>{escape(r["hauteur"])}</span><div class="track"><div class="bar" style="width:{r["pct_pixels_valides"]:.8f}%;background:{color}"></div></div><strong>{display(r["pct_pixels_valides"])} %</strong></div>' for r,color in zip(rows,COLORS))
    doc=_t('gt244', display(sum((r['nb_pixels'] for r in rows))), display(sum((r['nb_polygones'] for r in rows))), display(math.fsum((r['surf_ha'] for r in rows))), bars, px_bars, ''.join(('<th>' + escape(h) + '</th>' for h in headings)), tr)
    published=[]
    try:
        with temps[0].open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=FIELDS,delimiter=';'); w.writeheader(); w.writerows(rows)
        temps[1].write_text(doc,encoding='utf-8')
        for temp,target in zip(temps,(csv_path,html_path)):
            temp.replace(target); published.append(target)
    except Exception:
        for p in published: p.unlink(missing_ok=True)
        raise
    finally:
        for p in temps: p.unlink(missing_ok=True)
    return csv_path,html_path
