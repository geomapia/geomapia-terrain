# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Statistiques des rasters originaux, indépendantes de la vectorisation."""
import csv
import json
import math
from html import escape
from pathlib import Path
import numpy as np
from .height_classes import THRESHOLDS, LABELS, COLORS
from .terrain_points import locate, GLOBAL_LIMIT, LOCAL_LIMIT
from .point_layers import point_name, MODEL_NAMES

# Classes altitudinales fixes, indépendantes de l'étirement du shader.
ALT = (0,100,200,300,500,750,1000,1500,2000,2500,3000,4000,5000)
ALT_COLORS = ('#5689ba','#3b925b','#72ad61','#a0c56d','#d5d887','#ead294','#d7ab65','#c58852','#ab664b','#92575c','#9b7889','#c0a9ad','#ddd2ce','#eeeeee')
EXACT_LIMIT = 13_000_000
SAMPLE_LIMIT = 1_000_000
FIELDS = ('produit','type','classe','borne_inf_m','borne_sup_m','borne_sup_incluse','nb_pixels','nb_polygones','surface_ha','pct_pixels_valides','pct_surface_valide','min_m','max_m','moyenne_m','ecart_type_m','p05_m','p25_m','mediane_m','p75_m','p95_m','amplitude_m','pixels_zone','pixels_grille','nodata_zone','couverture_pct','methode_quantiles','effectif_quantiles','methode_surface','reference_couverture','source','denivellation_m','categorie_point','type_point','rang_point','valeur_point_m','nb_candidats','ligne','colonne','x','y','scr_point','longitude','latitude')


def merge(acc, v):
    if not v.size: return
    n = int(v.size); mean = float(v.mean(dtype=np.float64)); m2 = float(np.sum((v-mean)**2,dtype=np.float64))
    old = acc['n']; total = old+n; delta = mean-acc['mean']
    acc['m2'] += m2+delta*delta*old*n/total
    acc['mean'] += delta*n/total; acc['n']=total
    acc['lo']=min(acc['lo'],float(v.min())); acc['hi']=max(acc['hi'],float(v.max()))


def accumulator():
    return dict(n=0,mean=0.,m2=0.,lo=math.inf,hi=-math.inf)


def moments(a):
    if not a['n']: return dict(min_m=None,max_m=None,moyenne_m=None,ecart_type_m=None,amplitude_m=None)
    return dict(min_m=a['lo'],max_m=a['hi'],moyenne_m=a['mean'],ecart_type_m=math.sqrt(max(0,a['m2']/a['n'])),amplitude_m=a['hi']-a['lo'])


def pixel_area_rows(srs,gt,y,h):
    """Plane projected area or ellipsoidal geographic cell area by row (m²)."""
    if srs is None: return None,'indisponible : SCR absent'
    if srs.IsProjected():
        unit=float(srs.GetLinearUnits()); area=abs(gt[1]*gt[5]-gt[2]*gt[4])*unit**2
        if math.isfinite(area) and area>0: return np.full(h,area),'surface plane dans le SCR projeté'
    if srs.IsGeographic() and gt[2]==0 and gt[4]==0:
        ang=float(srs.GetAngularUnits()); a=float(srs.GetSemiMajor()); inv=float(srs.GetInvFlattening())
        f=1/inv if inv>0 else 0.; e2=f*(2-f)
        lat=(gt[3]+np.arange(y,y+h+1,dtype=np.float64)*gt[5])*ang
        if np.all(np.isfinite(lat)) and np.max(np.abs(lat))<=math.pi/2+1e-10 and 0<=e2<1 and a>0 and abs(gt[1]*ang)<=2*math.pi:
            u=np.sin(np.clip(lat,-math.pi/2,math.pi/2))
            if e2==0: primitive=u
            else:
                e=math.sqrt(e2); primitive=(u/(1-e2*u*u)+np.arctanh(e*u)/e)/2
            areas=abs(gt[1]*ang)*a*a*(1-e2)*np.abs(np.diff(primitive))
            if np.all(np.isfinite(areas)) and np.all(areas>0): return areas,'surface ellipsoïdale par cellule (SCR géographique)'
    return None,'indisponible : grille ou SCR non pris en charge'


def chunks(ds,band,progress=None):
    w,h=ds.RasterXSize,ds.RasterYSize; mask=band.GetMaskBand(); nd=band.GetNoDataValue()
    gt=ds.GetGeoTransform(); srs=ds.GetSpatialRef()
    for y in range(0,h,512):
        bh=min(512,h-y); areas,method=pixel_area_rows(srs,gt,y,bh)
        for x in range(0,w,512):
            bw=min(512,w-x); a=band.ReadAsArray(x,y,bw,bh); m=mask.ReadAsArray(x,y,bw,bh)
            if a is None or m is None: raise RuntimeError('Lecture raster ou masque impossible.')
            if np.iscomplexobj(a): raise RuntimeError('Raster altimétrique réel requis.')
            ok=(m!=0)&np.isfinite(a)
            if nd is not None and math.isfinite(nd): ok &= a!=nd
            iy,ix=np.nonzero(ok)
            yield a[ok].astype(np.float64), None if areas is None else areas[iy], (iy+y)*np.int64(w)+ix+x, method
            if progress: progress(min(1.,(y*w+x*bh+bw*bh)/(w*h)))


def class_spec(role):
    if role=='nDSM': return np.array(THRESHOLDS,dtype=float),LABELS,COLORS
    labels=[f'< {ALT[0]} m']+[f'{a}–{b} m' for a,b in zip(ALT,ALT[1:])]+[f'≥ {ALT[-1]} m']
    return np.array(ALT,dtype=float),labels,ALT_COLORS


def histogram_edges(lo,hi):
    if lo==hi: return np.array([lo,hi])
    return np.unique(np.linspace(lo,hi,21))


def describe(ds,role,zone=None,polygon_counts=None,progress=None):
    b=ds.GetRasterBand(1)
    if b.GetScale() not in (None,1) or b.GetOffset() not in (None,0): raise RuntimeError('Convertir d’abord les valeurs en mètres.')
    unit=(b.GetUnitType() or '').strip().lower()
    if unit and unit not in ('m','metre','meter','metres','meters','mètre','mètres'): raise RuntimeError('Unité verticale non métrique : '+unit)
    total=int(ds.RasterXSize)*int(ds.RasterYSize); denominator=int(zone) if zone is not None else total
    ref='zone demandée (rapport acquisition)' if zone is not None else 'grille entière du raster local'
    exact=total<=EXACT_LIMIT; stride=1 if exact else math.ceil(total/SAMPLE_LIMIT)
    glob=accumulator(); sample=[]; surface=0.; area_ok=True; method='';
    for v,a,idx,method_i in chunks(ds,b,lambda x:progress(.4*x) if progress else None):
        merge(glob,v)
        if a is None: area_ok=False; method=method_i
        elif area_ok: surface+=float(a.sum()); method=method_i
        if v.size:
            q=v if exact else v[idx%stride==0]
            if q.size: sample.append(q)
    n=glob['n']
    if denominator<0 or denominator>total or n>denominator: raise RuntimeError('Effectifs zone/raster incohérents.')
    qdata=np.concatenate(sample) if sample else np.array([],dtype=float); sample=[]
    quant=np.percentile(qdata,[5,25,50,75,95]) if qdata.size else [None]*5
    qm='exacts (tous les pixels valides)' if exact else f'estimés (1 cellule sur {stride}, ordre raster)'
    common=dict(produit=role,methode_surface=method,reference_couverture=ref,source=ds.GetDescription())
    summary=dict(common,type='synthese',nb_pixels=n,surface_ha=surface/10000 if area_ok else None,pixels_zone=denominator,pixels_grille=total,nodata_zone=denominator-n,couverture_pct=100*n/denominator if denominator else None,methode_quantiles=qm,effectif_quantiles=int(qdata.size),**moments(glob))
    summary.update(dict(zip(('p05_m','p25_m','mediane_m','p75_m','p95_m'),map(lambda x:None if x is None else float(x),quant))))
    del qdata
    edges,labels,colors=class_spec(role); cls=[accumulator() for _ in labels]; ca=np.zeros(len(cls))
    he=histogram_edges(glob['lo'],glob['hi']) if n else np.array([]); hc=np.zeros(max(0,len(he)-1),dtype=np.int64); ha=np.zeros(len(hc))
    for v,a,idx,method_i in chunks(ds,b,lambda x:progress(.4+.4*x) if progress else None):
        if not v.size: continue
        ci=np.searchsorted(edges,v,side='right')
        for k in np.unique(ci): merge(cls[k],v[ci==k])
        if area_ok: ca+=np.bincount(ci,weights=a,minlength=len(cls))
        hi=np.clip(np.searchsorted(he,v,side='right')-1,0,len(hc)-1)
        hc+=np.bincount(hi,minlength=len(hc))
        if area_ok: ha+=np.bincount(hi,weights=a,minlength=len(hc))
    def shares(k,ar):
        return dict(nb_pixels=int(k),surface_ha=float(ar/10000) if area_ok else None,pct_pixels_valides=100*int(k)/n if n else None,pct_surface_valide=100*float(ar)/surface if area_ok and surface else None)
    classes=[]
    for i,(c,label,color) in enumerate(zip(cls,labels,colors)):
        row=dict(common,type='classe',classe=label,borne_inf_m=float(edges[i-1]) if i else None,borne_sup_m=float(edges[i]) if i<len(edges) else None,borne_sup_incluse='non',**shares(c['n'],ca[i]),**moments(c))
        if polygon_counts is not None and role=='nDSM': row['nb_polygones']=polygon_counts.get(i+1,0)
        classes.append(row)
    hist=[dict(common,type='histogramme',classe=f'{he[i]:.8g} – {he[i+1]:.8g} m',borne_inf_m=float(he[i]),borne_sup_m=float(he[i+1]),borne_sup_incluse='oui' if i==len(hc)-1 else 'non',**shares(hc[i],ha[i])) for i in range(len(hc))]
    if sum(c['n'] for c in cls)!=n or int(hc.sum())!=n: raise RuntimeError('Effectifs statistiques incohérents.')
    if area_ok and (not math.isclose(float(ca.sum()),surface,rel_tol=1e-9,abs_tol=1e-6) or not math.isclose(float(ha.sum()),surface,rel_tol=1e-9,abs_tol=1e-6)): raise RuntimeError('Superficies statistiques incohérentes.')
    if role in ('DTM','DSM'): summary['denivellation_m']=summary['amplitude_m']
    points,counts=locate(ds,summary,lambda f:progress(.8+.2*f) if progress else None)
    summary['_points']=points; summary['_point_counts']=counts
    return summary,classes,hist,colors


def fmt(v):
    if v is None: return '—'
    if isinstance(v,(int,np.integer)): return f'{v:,}'.replace(',','\u202f')
    if isinstance(v,(float,np.floating)): return f'{v:,.2f}'.replace(',','\u202f').replace('.',',')
    return escape(str(v))


def table(rows,columns):
    return '<div class="wrap"><table><thead><tr>'+''.join('<th>'+escape(title)+'</th>' for key,title in columns)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+fmt(r.get(key))+'</td>' for key,title in columns)+'</tr>' for r in rows)+'</tbody></table></div>'


def bars(rows,colors,key):
    if not rows or all(r.get(key) is None for r in rows): return '<p>Non disponible.</p>'
    return ''.join(f'<div class="barrow"><span>{fmt(r["classe"])}</span><div class="track"><div class="bar" style="width:{max(0,min(100,r.get(key) or 0)):.8f}%;background:{c}"></div></div><strong>{fmt(r.get(key))} %</strong></div>' for r,c in zip(rows,colors))


def hypsometry(hist,summary):
    if not hist: return '<p>Aucune donnée valide.</p>'
    area=summary['surface_ha'] is not None; key='surface_ha' if area else 'nb_pixels'; total=sum(r[key] for r in hist)
    if not total: return '<p>Aucune donnée valide.</p>'
    lo=hist[0]['borne_inf_m']; hi=hist[-1]['borne_sup_m']
    if lo==hi: return '<p>Relief constant : '+fmt(lo)+' m.</p>'
    remaining=total; pts=[(100.,lo)]
    for r in hist:
        remaining-=r[key]; pts.append((max(0.,100*remaining/total),r['borne_sup_m']))
    # at maximum the final edge is inclusive: final point is strictly above maximum (0%).
    coords=' '.join(f'{66+5.5*x:.2f},{235-190*(z-lo)/(hi-lo):.2f}' for x,z in pts)
    ticks=''.join(f'<text x="{66+5.5*x}" y="255" text-anchor="middle">{x}</text><line x1="{66+5.5*x}" x2="{66+5.5*x}" y1="45" y2="235" stroke="#dce5e5"/>' for x in (0,25,50,75,100))
    return f'<svg viewBox="0 0 660 286" role="img" aria-label="Courbe hypsométrique" style="width:100%;max-width:680px"><g font-size="12" fill="#233a40">{ticks}<path d="M66 45 V235 H616" fill="none" stroke="#233a40"/><polyline points="{coords}" fill="none" stroke="#17776b" stroke-width="3"/><text x="59" y="49" text-anchor="end">{fmt(hi)}</text><text x="59" y="235" text-anchor="end">{fmt(lo)}</text><text x="66" y="28">Altitude (m)</text><text x="340" y="277" text-anchor="middle">{"Surface" if area else "Pixels"} au-dessus du seuil (%)</text></g></svg><p>Courbe discrétisée aux bornes des intervalles de l’histogramme. Dernier point : au-dessus du maximum.</p>'


def analysis_text(s, classes):
    """Descriptive interpretation; never infer land cover or spatial configuration."""
    if not s['nb_pixels']:
        return '<p>Aucune valeur exploitable : il est impossible de caractériser ce modèle dans la zone étudiée.</p>'
    role=s['produit']; area=s['surface_ha'] is not None
    key='pct_surface_valide' if area else 'pct_pixels_valides'
    subject='de la superficie valide' if area else 'des pixels valides'
    measured='altitudes du terrain' if role=='DTM' else 'altitudes de surface' if role=='DSM' else 'hauteurs relatives'
    p=[f'Les {measured} varient de <b>{fmt(s["min_m"])} à {fmt(s["max_m"])} m</b>, avec {"une dénivellation totale" if role == "DTM" else "une dénivellation de surface" if role == "DSM" else "un écart total des hauteurs relatives"} de {fmt(s["amplitude_m"])} m. La moyenne est de {fmt(s["moyenne_m"])} m.']
    if s['p25_m'] is not None and s['p75_m'] is not None:
        approx='environ ' if not s['methode_quantiles'].startswith('exacts') else ''
        p.append(f'La moitié centrale des valeurs se situe {approx}entre {fmt(s["p25_m"])} et {fmt(s["p75_m"])} m ; la médiane est de {fmt(s["mediane_m"])} m. Cette plage décrit la dispersion habituelle, sans être déterminée par les seules valeurs extrêmes.')
    valid=[r for r in classes if r.get(key) is not None and r['nb_pixels']>0]
    if valid:
        best=max(valid,key=lambda r:r[key]); tied=[r for r in valid if math.isclose(r[key],best[key],abs_tol=1e-9)]
        if len(tied)==1:
            p.append(f'La classe la plus représentée est <b>{fmt(best["classe"])}</b> : {fmt(best[key])} % {subject}.' + (' Elle rassemble à elle seule plus de la moitié des données valides.' if best[key]>50 else ''))
        else:
            p.append('Plusieurs classes arrivent à égalité en proportion : '+', '.join(fmt(r['classe']) for r in tied)+'.')
    if role in ('DTM','DSM') and len(classes)>1:
        pairs=[(a,b,a[key]+b[key]) for a,b in zip(classes,classes[1:]) if a.get(key) is not None and b.get(key) is not None and a['nb_pixels'] and b['nb_pixels'] and a['borne_inf_m'] is not None and b['borne_sup_m'] is not None]
        if pairs:
            a,b,pct=max(pairs,key=lambda x:x[2])
            if pct>50:
                p.append(f'Les deux classes contiguës de {fmt(a["borne_inf_m"])} à moins de {fmt(b["borne_sup_m"])} m regroupent {fmt(pct)} % {subject} : plus de la moitié des données valides en termes de '+('superficie.' if area else 'nombre de pixels.'))
    if role=='nDSM':
        def share(pred):
            vals=[r[key] for r in classes if pred(r) and r.get(key) is not None]
            return sum(vals) if vals else None
        low=share(lambda r:r['borne_inf_m'] is not None and r['borne_inf_m']>=0 and r['borne_sup_m'] is not None and r['borne_sup_m']<=3)
        high=share(lambda r:r['borne_inf_m'] is not None and r['borne_inf_m']>=10)
        neg=share(lambda r:r['borne_sup_m']==0)
        if low is not None and high is not None:
            p.append(f'Les hauteurs de 0 à moins de 3 m occupent {fmt(low)} % {subject}, contre {fmt(high)} % pour les valeurs de 10 m et plus. '+('Les faibles hauteurs relatives sont donc majoritaires.' if low>50 else 'Ces proportions permettent de comparer les faibles et fortes hauteurs relatives.'))
        if neg is not None and neg>0: p.append(f'Les valeurs négatives représentent {fmt(neg)} % {subject} ; elles nécessitent un contrôle des modèles et de leur alignement.')
        p.append('Ces valeurs ne permettent pas de distinguer à elles seules végétation, constructions et artefacts. Des données d’occupation du sol ou des observations de terrain sont nécessaires.')
    elif role=='DTM':
        p.append('La distribution des altitudes renseigne sur l’étagement du relief. Elle ne suffit pas à déterminer la pente, la rugosité ou l’organisation des versants.')
    else:
        p.append('Ce modèle représente les altitudes de surface. Il combine les variations du terrain et celles des éléments en surface ; il ne mesure pas directement leur hauteur au-dessus du sol.')
    return ''.join('<p>'+x+'</p>' for x in p)


def points_html(s):
    rows=s.get('_points',[]); counts=s.get('_point_counts',{})
    if not rows: return ''
    def coord(r):
        if r.get('longitude') is not None and r.get('latitude') is not None:
            return f'{r["latitude"]:.6f}°, {r["longitude"]:.6f}° (lat., lon.)'
        if r.get('x') is not None: return f'{fmt(r["x"])}, {fmt(r["y"])} ({fmt(r["scr_point"])})'
        return f'Ligne {r["ligne"]}, colonne {r["colonne"]} (indices à partir de 0)'
    def point_table(kind):
        data=[r for r in rows if r['categorie_point']==kind]
        return table([dict(r,position=coord(r)) for r in data],[('rang_point','N°'),('valeur_point_m','Valeur (m)'),('position','Coordonnées')])
    role=s['produit']; high,low=point_name(role,'maximum'),point_name(role,'minimum'); out='<h3>'+MODEL_NAMES[role]+'</h3>'
    for kind,title in [('maximum',high),('minimum',low)]:
        data=[r for r in rows if r['categorie_point']==kind]
        if not data: continue
        r=data[0]; n=counts[kind]
        out+=f'<p><b>{title} : {fmt(r["valeur_point_m"])} m.</b> {escape(coord(r))}.'
        if n>1: out+=f' Cette valeur est atteinte dans {fmt(n)} cellules ; les {min(n,GLOBAL_LIMIT)} premières sont listées ci-dessous (ordre ligne-colonne).'
        out+='</p>'
        if n>1: out+=point_table(kind)
    if s['produit']=='DTM':
        out+='<details><summary>Sommets et minima topographiques locaux</summary><p>Ces points sont des candidats topographiques détectés dans le MNT, et non des sommets ou dépressions officiellement identifiés. Un sommet topographique local est strictement plus élevé que ses huit voisins immédiats ; un minimum topographique local est strictement plus bas. Les cellules sans données, les bordures et les plateaux à égalité sont exclus de cette détection locale.</p>'
        for kind,title in [('sommet_local','Sommets topographiques locaux les plus élevés'),('point_bas_local','Minima topographiques locaux les moins élevés')]:
            n=counts.get(kind,0); out+=f'<h4>{title}</h4><p>{fmt(n)} candidats détectés ; {min(n,LOCAL_LIMIT)} présentés, classés par altitude.</p>'
            if n: out+=point_table(kind)
        out+='</details>'
    return out+'<p>Les coordonnées correspondent au centre des cellules du raster ; leur précision dépend de la résolution et du modèle source.</p>'


def html_report(results,local=False,errors=None):
    sections=[]
    global_cols=[('produit','Modèle'),('nb_pixels','Pixels valides'),('nodata_zone','NoData zone'),('couverture_pct','Couverture (%)'),('surface_ha','Surface valide (ha)'),('min_m','Min (m)'),('max_m','Max (m)'),('moyenne_m','Moyenne (m)'),('mediane_m','Médiane (m)'),('ecart_type_m','Écart-type (m)')]
    names={'DTM':'Relief du terrain (MNT / DTM)','DSM':'Altitudes de surface (MNS / DSM)','nDSM':'Hauteurs relatives (nDSM)'}
    lead=[]
    for s,classes,hist,colors in results:
        role=s['produit']; key='pct_surface_valide' if s['surface_ha'] is not None else 'pct_pixels_valides'
        coverage=s['couverture_pct']; surf=s['surface_ha']; area_label='superficie valide' if key=='pct_surface_valide' else 'pixels valides'
        scope='de la grille locale' if local else 'de la zone demandée'
        cov='Couverture non disponible.' if coverage is None else f'{fmt(coverage)} % {scope} renseignés ; {fmt(s["nodata_zone"])} cellules sans données.'
        if surf is not None: cov+=f' Superficie valide : {fmt(surf/100)} km² ({fmt(surf)} ha).'
        lead.append(f'<p><b>{escape(role)}</b> — {cov}</p>')
        cols=[('classe','Classe'),('nb_pixels','Pixels')]+([('nb_polygones','Polygones')] if any('nb_polygones' in r for r in classes) else [])+[('surface_ha','Surface (ha)'),('pct_pixels_valides','% pixels'),('pct_surface_valide','% surface'),('min_m','Min (m)'),('max_m','Max (m)'),('moyenne_m','Moy. (m)'),('ecart_type_m','Écart-type (m)')]
        details=[('amplitude_m','Dénivellation totale (m)' if role=='DTM' else 'Dénivellation de surface (m)' if role=='DSM' else 'Écart total des hauteurs relatives (m)'),('p05_m','P05'),('p25_m','P25'),('mediane_m','P50'),('p75_m','P75'),('p95_m','P95')]
        active=[(r,c) for r,c in zip(classes,colors) if r['nb_pixels']>0]
        graph=bars([r for r,c in active],[c for r,c in active],key)
        readable_hist=[dict(r,classe=f'{fmt(r["borne_inf_m"])} – {fmt(r["borne_sup_m"])} m') for r in hist]
        section=f'<section><h2>{names[role]}</h2><div class="analysis">{analysis_text(s,classes)}</div><h3>Répartition des {area_label} par classe</h3>'+graph
        section+=points_html(s)
        if role=='DTM': section+='<h3>Courbe hypsométrique</h3><p>Pour chaque altitude, la courbe indique la proportion '+('de la superficie valide' if key=='pct_surface_valide' else 'des pixels valides')+' située au-dessus du seuil (approximation par classes de l’histogramme).</p>'+hypsometry(hist,s)
        section+='<details><summary>Consulter les statistiques détaillées</summary>'+table([s],details)+f'<p>Quantiles : {fmt(s["methode_quantiles"])} ; effectif {fmt(s["effectif_quantiles"])}. Surface : {fmt(s["methode_surface"])}. Couverture : {fmt(s["reference_couverture"])}. Source : {fmt(s["source"])}</p>'+table(classes,cols)+'<h3>Histogramme — % pixels valides</h3>'+bars(readable_hist,['#18776b']*len(hist),'pct_pixels_valides')+'</details>'
        sections.append(section+'</section>')
    warning='' if not errors else '<h2>Produits non analysés</h2><p>'+ '<br>'.join(escape(e) for e in errors)+'</p>'
    return '''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Geomapia Terrain — Analyse géographique</title><style>*{box-sizing:border-box}body{font:16px/1.65 Arial,sans-serif;color:#233a40;background:#f4f7f7;margin:0}main{max-width:1080px;margin:auto;padding:24px}header{border-bottom:3px solid #18776b;padding-bottom:12px}h1{margin-bottom:0;line-height:1.2}section{background:white;padding:24px;margin-top:24px;border:1px solid #dce4e4}h2{color:#125f56;line-height:1.25}h3{font-size:17px;margin-top:24px}.analysis{max-width:85ch}.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;background:white;font-size:13px}th,td{padding:7px;text-align:right;border-bottom:1px solid #dce4e4;white-space:nowrap}th{background:#175d55;color:white}th:first-child,td:first-child{text-align:left}.barrow{display:grid;grid-template-columns:minmax(90px,1fr) 3fr 80px;gap:10px;align-items:center;margin:5px 0;font-size:14px}.track{height:16px;background:#e1e7e7}.bar{height:100%;box-shadow:inset 0 0 0 1px #0002}details{margin-top:20px;border-top:1px solid #dce4e4;padding-top:12px}summary{cursor:pointer;font-weight:bold;color:#125f56}footer{margin-top:24px;border-top:1px solid #a8baba;padding-top:12px;font-size:14px}a{color:#125f56}@media(max-width:500px){main{padding:12px}section{padding:14px}.barrow{grid-template-columns:90px 1fr 65px;gap:5px}}@media print{body{background:white}section{padding:8px}*{print-color-adjust:exact}}</style></head><body><main><header><h1>Analyse géographique de la zone étudiée</h1><p>Geomapia Terrain 1.1.0 · Rapport automatique</p></header><section><h2>Étendue et couverture de l’analyse</h2>'''+''.join(lead)+'''<p>Les proportions décrivent uniquement les données valides. Une couverture incomplète peut limiter la représentativité des résultats.</p><details><summary>Tableau de synthèse des modèles</summary>'''+table([r[0] for r in results],global_cols)+'''</details></section>'''+warning+''.join(sections)+'''<details><summary>Méthodes et limites d’interprétation</summary><p>NoData, masques GDAL et valeurs non finies exclus. Les pourcentages de classes portent sur les données valides. La couverture en ligne utilise les pixels de la zone demandée ; en mode local, ceux de la grille entière. Les statistiques sont pondérées par pixel (écart-type de population). Les surfaces projetées sont planes, et non des surfaces de versant. Les quantiles sont exacts jusqu’à 13 millions de cellules par grille ; au-delà, ils utilisent un échantillonnage systématique explicitement indiqué. Les autres effectifs et statistiques utilisent tous les pixels valides. Classes d’altitude fixes pour DTM/DSM, indépendantes du shader ; classes Geomapia Shader Height pour nDSM. Bornes inférieures incluses et supérieures exclues, sauf dernière borne de l’histogramme. Le nDSM est une différence de modèles, pas une mesure validée de hauteur d’arbres ou de bâtiments. Les altitudes sont supposées exprimées en mètres pour les fichiers locaux sans unité déclarée. Les textes sont générés par des règles descriptives à partir des statistiques ; ils ne déduisent ni les processus géomorphologiques, ni l’occupation du sol, ni la localisation des classes. La dénivellation totale désigne la différence entre les altitudes maximale et minimale. Les extrema sont recherchés sur toutes les cellules valides ; les extrema locaux du MNT utilisent un voisinage de 3 × 3 cellules (8 voisins valides, inégalité stricte). La liste est limitée à cinq cellules par extrême global et dix par type d’extrême local ; les effectifs indiquent tous les candidats. Ce critère ne mesure pas la proéminence et ne détecte pas les sommets plats.</p></details><footer>Conception : <a href="https://brahimjaziri.jimdofree.com/">Brahim Jaziri</a> · <a href="https://geomapia.tn/">Geomapia</a><br>'''+('Source : rasters locaux fournis par l’utilisateur.' if local else 'Source : Google GEM-15 v1.1 — This dataset is produced by Google. CC BY 4.0.')+'</footer></main></body></html>'


def write_reports(paths,folder,local=False,polygon_counts=None,progress=None,points_out=None):
    from osgeo import gdal
    folder=Path(folder); report=folder/'rapport_acquisition.json'; zone=None
    if not local:
        zone=json.loads(report.read_text(encoding='utf-8'))['pixels_zone']
    results=[]; errors=[]
    for i,(role,path) in enumerate(paths.items()):
        ds=None
        try:
            ds=gdal.Open(str(path),gdal.GA_ReadOnly)
            if ds is None: raise RuntimeError('Raster illisible.')
            results.append(describe(ds,role,zone,polygon_counts,lambda f:progress((i+f)/len(paths),role) if progress else None))
        except Exception as e:
            if str(e)=='Statistiques annulées.': raise
            errors.append(role+' : '+str(e))
        finally: ds=None
    if not results: raise RuntimeError('; '.join(errors))
    targets=[folder/'Statistiques_Geomapia.csv',folder/'Statistiques_Geomapia.html']; temps=[p.with_suffix(p.suffix+'.tmp') for p in targets]; published=[]
    try:
        with temps[0].open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=FIELDS,delimiter=';'); writer.writeheader()
            for s,c,h,_ in results: writer.writerows([{k:v for k,v in s.items() if not k.startswith('_')}]+c+h+[dict(r,type_point=point_name(r['produit'],r['categorie_point'])) for r in s.get('_points',[])])
        temps[1].write_text(html_report(results,local,errors),encoding='utf-8')
        for temp,target in zip(temps,targets): temp.replace(target); published.append(target)
    except Exception:
        for p in published: p.unlink(missing_ok=True)
        raise
    finally:
        for p in temps: p.unlink(missing_ok=True)
    if points_out is not None:
        for summary,_,_,_ in results: points_out.extend(summary.get('_points',[]))
    return targets[0],targets[1],errors
