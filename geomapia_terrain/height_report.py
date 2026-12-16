# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Class summaries from the validated polygon statistics, without new dependencies."""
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
            raise RuntimeError('Statistiques polygonales invalides.')
        b = bins[k-1]; old = b['n']; total = old+n; delta = mean-b['mean']
        b['m2'] += n*sd**2 + delta**2 * old*n/total
        b['mean'] += delta*n/total
        b['n']=total; b['p']+=1; b['area']+=area
        b['lo']=lo if b['lo'] is None else min(b['lo'],lo)
        b['hi']=hi if b['hi'] is None else max(b['hi'],hi)
    n_total = sum(b['n'] for b in bins); area_total = math.fsum(b['area'] for b in bins)
    if not n_total or not area_total:
        raise RuntimeError('Aucun pixel valide pour la synthèse nDSM.')
    return [dict(zip(FIELDS,(i,label,b['p'],b['n'],b['area'],b['area']/10000,
              100*b['n']/n_total,100*b['area']/area_total,b['lo'],b['hi'],
              b['mean'] if b['n'] else None, math.sqrt(max(0,b['m2']/b['n'])) if b['n'] else None)))
            for i,(label,b) in enumerate(zip(LABELS,bins),1)]


def write_reports(features, folder):
    rows=summarize(features); folder=Path(folder)
    csv_path=folder/'Statistiques_nDSM.csv'; html_path=folder/'Statistiques_nDSM.html'
    temps=[p.with_suffix(p.suffix+'.tmp') for p in (csv_path,html_path)]
    def display(x):
        if x is None: return '—'
        if isinstance(x,int): return f'{x:,}'.replace(',','\u202f')
        if isinstance(x,float): return f'{x:,.2f}'.replace(',','\u202f').replace('.',',')
        return escape(str(x))
    headings=('Classe','Polygones','Pixels','Surface (ha)','% pixels','% surface','Min (m)','Max (m)','Moy. (m)','Écart-type (m)')
    keys=('hauteur','nb_polygones','nb_pixels','surf_ha','pct_pixels_valides','pct_surface_valide','h_min','h_max','h_moy','h_std')
    tr=''.join('<tr>'+''.join('<td>'+display(r[k])+'</td>' for k in keys)+'</tr>' for r in rows)
    bars=''.join(f'<div class="barrow"><span>{escape(r["hauteur"])}</span><div class="track"><div class="bar" style="width:{r["pct_surface_valide"]:.8f}%;background:{color}"></div></div><strong>{display(r["pct_surface_valide"])} %</strong></div>' for r,color in zip(rows,COLORS))
    px_bars=''.join(f'<div class="barrow"><span>{escape(r["hauteur"])}</span><div class="track"><div class="bar" style="width:{r["pct_pixels_valides"]:.8f}%;background:{color}"></div></div><strong>{display(r["pct_pixels_valides"])} %</strong></div>' for r,color in zip(rows,COLORS))
    doc=f'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Geomapia Terrain — Statistiques nDSM</title><style>
    *{{box-sizing:border-box}}body{{font:15px/1.55 Arial,sans-serif;color:#233a40;background:#f4f7f7;margin:0}}main{{max-width:1100px;margin:0 auto;padding:32px 24px}}header{{border-bottom:3px solid #18776b;padding-bottom:14px}}h1{{font-size:29px;margin:0}}h2{{font-size:20px;margin-top:28px}}.metrics{{display:flex;flex-wrap:wrap;gap:24px;background:white;padding:18px;margin:20px 0}}.metrics b{{display:block;font-size:23px;color:#125f56}}.barrow{{display:grid;grid-template-columns:95px 1fr 90px;gap:12px;align-items:center;margin:8px 0}}.track{{height:18px;background:#e1e7e7;border-radius:3px;overflow:hidden}}.bar{{height:100%;box-shadow:inset 0 0 0 1px #0002}}.wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;background:white;font-size:13px}}th,td{{padding:8px;border-bottom:1px solid #dce4e4;text-align:right;white-space:nowrap}}th{{background:#175d55;color:white}}td:first-child,th:first-child{{text-align:left}}footer{{margin-top:30px;border-top:1px solid #a8baba;padding-top:12px;font-size:13px}}a{{color:#125f56}}@media print{{body{{background:white}}main{{padding:0}}*{{print-color-adjust:exact}}}}
    </style></head><body><main><header><h1>Statistiques nDSM</h1><div>Geomapia Terrain 1.1.0 · Synthèse par classe de hauteur</div></header>
    <div class="metrics"><div>Pixels valides<b>{display(sum(r['nb_pixels'] for r in rows))}</b></div><div>Polygones<b>{display(sum(r['nb_polygones'] for r in rows))}</b></div><div>Surface valide (ha)<b>{display(math.fsum(r['surf_ha'] for r in rows))}</b></div></div>
    <h2>Répartition des superficies valides</h2>{bars}<h2>Répartition des pixels valides</h2>{px_bars}<h2>Tableau détaillé</h2><div class="wrap"><table><thead><tr>{''.join('<th>'+escape(h)+'</th>' for h in headings)}</tr></thead><tbody>{tr}</tbody></table></div>
    <h2>Notes méthodologiques</h2><p>Classes Geomapia Shader Height, bornes inférieures incluses et supérieures exclues. Les NoData sont exclus : les pourcentages portent sur les seuls pixels ou surfaces valides vectorisés, et non sur l’ensemble de l’emprise. Les moyennes et écarts-types de population sont pondérés par le nombre de pixels, à partir des statistiques par polygone. Superficie plane dans le SCR projeté ou ellipsoïdale WGS84 pour un SCR géographique. Les classes vides ont des effectifs et surfaces nuls et des statistiques de hauteur non définies. Le nDSM est une hauteur relative expérimentale, pas une mesure validée de la hauteur des arbres ou bâtiments.</p>
    <footer>Conception : <a href="https://brahimjaziri.jimdofree.com/">Brahim Jaziri</a> · <a href="https://geomapia.tn/">Geomapia</a><br>Source : nDSM traité (GEM-15 ou raster local fourni par l’utilisateur). Pour GEM-15 : This dataset is produced by Google. CC BY 4.0.</footer></main></body></html>'''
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
