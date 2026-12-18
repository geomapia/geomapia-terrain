# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Statistiques des rasters originaux, indépendantes de la vectorisation."""
from .export_names import filename as export_name
from .language import tr as _t, decimal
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
    if srs is None: return None,_t('gt566')
    if srs.IsProjected():
        unit=float(srs.GetLinearUnits()); area=abs(gt[1]*gt[5]-gt[2]*gt[4])*unit**2
        if math.isfinite(area) and area>0: return np.full(h,area),_t('gt567')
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
            if np.all(np.isfinite(areas)) and np.all(areas>0): return areas,_t('gt568')
    return None,_t('gt569')


def chunks(ds,band,progress=None):
    w,h=ds.RasterXSize,ds.RasterYSize; mask=band.GetMaskBand(); nd=band.GetNoDataValue()
    gt=ds.GetGeoTransform(); srs=ds.GetSpatialRef()
    for y in range(0,h,512):
        bh=min(512,h-y); areas,method=pixel_area_rows(srs,gt,y,bh)
        for x in range(0,w,512):
            bw=min(512,w-x); a=band.ReadAsArray(x,y,bw,bh); m=mask.ReadAsArray(x,y,bw,bh)
            if a is None or m is None: raise RuntimeError(_t('gt570'))
            if np.iscomplexobj(a): raise RuntimeError(_t('gt571'))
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
    if b.GetScale() not in (None,1) or b.GetOffset() not in (None,0): raise RuntimeError(_t('gt575'))
    unit=(b.GetUnitType() or '').strip().lower()
    if unit and unit not in ('m','metre','meter','metres','meters','mètre','mètres'): raise RuntimeError(_t('gt576')+unit)
    total=int(ds.RasterXSize)*int(ds.RasterYSize); denominator=int(zone) if zone is not None else total
    ref=_t('gt577') if zone is not None else _t('gt578')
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
    if denominator<0 or denominator>total or n>denominator: raise RuntimeError(_t('gt579'))
    qdata=np.concatenate(sample) if sample else np.array([],dtype=float); sample=[]
    quant=np.percentile(qdata,[5,25,50,75,95]) if qdata.size else [None]*5
    qm=_t('gt580') if exact else _t('gt581', stride)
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
    if sum(c['n'] for c in cls)!=n or int(hc.sum())!=n: raise RuntimeError(_t('gt587'))
    if area_ok and (not math.isclose(float(ca.sum()),surface,rel_tol=1e-9,abs_tol=1e-6) or not math.isclose(float(ha.sum()),surface,rel_tol=1e-9,abs_tol=1e-6)): raise RuntimeError(_t('gt588'))
    if role in ('DTM','DSM'): summary['denivellation_m']=summary['amplitude_m']
    points,counts=locate(ds,summary,lambda f:progress(.8+.2*f) if progress else None)
    summary['_points']=points; summary['_point_counts']=counts
    return summary,classes,hist,colors


def fmt(v):
    if v is None: return '—'
    if isinstance(v,(int,np.integer)): return f'{v:,}'.replace(',','\u202f')
    if isinstance(v,(float,np.floating)): return decimal(f'{v:,.2f}'.replace(',','\u202f'))
    return escape(str(v))


def table(rows,columns):
    return '<div class="wrap"><table><thead><tr>'+''.join('<th>'+escape(title)+'</th>' for key,title in columns)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+fmt(r.get(key))+'</td>' for key,title in columns)+'</tr>' for r in rows)+'</tbody></table></div>'


def bars(rows,colors,key):
    if not rows or all(r.get(key) is None for r in rows): return _t('gt594')
    return ''.join(f'<div class="barrow"><span>{fmt(r["classe"])}</span><div class="track"><div class="bar" style="width:{max(0,min(100,r.get(key) or 0)):.8f}%;background:{c}"></div></div><strong>{fmt(r.get(key))} %</strong></div>' for r,c in zip(rows,colors))


def hypsometry(hist,summary):
    if not hist: return _t('gt595')
    area=summary['surface_ha'] is not None; key='surface_ha' if area else 'nb_pixels'; total=sum(r[key] for r in hist)
    if not total: return _t('gt595')
    lo=hist[0]['borne_inf_m']; hi=hist[-1]['borne_sup_m']
    if lo==hi: return _t('gt596')+fmt(lo)+' m.</p>'
    remaining=total; pts=[(100.,lo)]
    for r in hist:
        remaining-=r[key]; pts.append((max(0.,100*remaining/total),r['borne_sup_m']))
    # at maximum the final edge is inclusive: final point is strictly above maximum (0%).
    coords=' '.join(f'{66+5.5*x:.2f},{235-190*(z-lo)/(hi-lo):.2f}' for x,z in pts)
    ticks=''.join(f'<text x="{66+5.5*x}" y="255" text-anchor="middle">{x}</text><line x1="{66+5.5*x}" x2="{66+5.5*x}" y1="45" y2="235" stroke="#dce5e5"/>' for x in (0,25,50,75,100))
    return _t('gt599', ticks, coords, fmt(hi), fmt(lo), _t('gt600') if area else 'Pixels')


def analysis_text(s, classes):
    """Descriptive interpretation; never infer land cover or spatial configuration."""
    if not s['nb_pixels']:
        return _t('gt601')
    role=s['produit']; area=s['surface_ha'] is not None
    key='pct_surface_valide' if area else 'pct_pixels_valides'
    subject=_t('gt602') if area else _t('gt603')
    measured=_t('gt604') if role=='DTM' else _t('gt605') if role=='DSM' else _t('gt606')
    p=[_t('gt607', measured, fmt(s['min_m']), fmt(s['max_m']), _t('gt608') if role == 'DTM' else _t('gt609') if role == 'DSM' else _t('gt610'), fmt(s['amplitude_m']), fmt(s['moyenne_m']))]
    if s['p25_m'] is not None and s['p75_m'] is not None:
        approx=_t('gt612') if not s['methode_quantiles'].startswith(_t('gt611')) else ''
        p.append(_t('gt613', approx, fmt(s['p25_m']), fmt(s['p75_m']), fmt(s['mediane_m'])))
    valid=[r for r in classes if r.get(key) is not None and r['nb_pixels']>0]
    if valid:
        best=max(valid,key=lambda r:r[key]); tied=[r for r in valid if math.isclose(r[key],best[key],abs_tol=1e-9)]
        if len(tied)==1:
            p.append(_t('gt614', fmt(best['classe']), fmt(best[key]), subject) + (_t('gt615') if best[key]>50 else ''))
        else:
            p.append(_t('gt616')+', '.join(fmt(r['classe']) for r in tied)+'.')
    if role in ('DTM','DSM') and len(classes)>1:
        pairs=[(a,b,a[key]+b[key]) for a,b in zip(classes,classes[1:]) if a.get(key) is not None and b.get(key) is not None and a['nb_pixels'] and b['nb_pixels'] and a['borne_inf_m'] is not None and b['borne_sup_m'] is not None]
        if pairs:
            a,b,pct=max(pairs,key=lambda x:x[2])
            if pct>50:
                p.append(_t('gt617', fmt(a['borne_inf_m']), fmt(b['borne_sup_m']), fmt(pct), subject)+(_t('gt618') if area else _t('gt619')))
    if role=='nDSM':
        def share(pred):
            vals=[r[key] for r in classes if pred(r) and r.get(key) is not None]
            return sum(vals) if vals else None
        low=share(lambda r:r['borne_inf_m'] is not None and r['borne_inf_m']>=0 and r['borne_sup_m'] is not None and r['borne_sup_m']<=3)
        high=share(lambda r:r['borne_inf_m'] is not None and r['borne_inf_m']>=10)
        neg=share(lambda r:r['borne_sup_m']==0)
        if low is not None and high is not None:
            p.append(_t('gt620', fmt(low), subject, fmt(high))+(_t('gt621') if low>50 else _t('gt622')))
        if neg is not None and neg>0: p.append(_t('gt623', fmt(neg), subject))
        p.append(_t('gt624'))
    elif role=='DTM':
        p.append(_t('gt625'))
    else:
        p.append(_t('gt626'))
    return ''.join('<p>'+x+'</p>' for x in p)


def points_html(s):
    rows=s.get('_points',[]); counts=s.get('_point_counts',{})
    if not rows: return ''
    def coord(r):
        if r.get('longitude') is not None and r.get('latitude') is not None:
            return f'{r["latitude"]:.6f}°, {r["longitude"]:.6f}° (lat., lon.)'
        if r.get('x') is not None: return f'{fmt(r["x"])}, {fmt(r["y"])} ({fmt(r["scr_point"])})'
        return _t('gt630', r['ligne'], r['colonne'])
    def point_table(kind):
        data=[r for r in rows if r['categorie_point']==kind]
        return table([dict(r,position=coord(r)) for r in data],[('rang_point',_t('gt631')),('valeur_point_m',_t('gt632')),('position',_t('gt634'))])
    role=s['produit']; high,low=point_name(role,'maximum'),point_name(role,'minimum'); out='<h3>'+_t(MODEL_NAMES[role])+'</h3>'
    for kind,title in [('maximum',high),('minimum',low)]:
        data=[r for r in rows if r['categorie_point']==kind]
        if not data: continue
        r=data[0]; n=counts[kind]
        out+=f'<p><b>{title} : {fmt(r["valeur_point_m"])} m.</b> {escape(coord(r))}.'
        if n>1: out+=_t('gt638', fmt(n), min(n, GLOBAL_LIMIT))
        out+='</p>'
        if n>1: out+=point_table(kind)
    if s['produit']=='DTM':
        out+=_t('gt639')
        for kind,title in [('sommet_local',_t('gt640')),('point_bas_local',_t('gt641'))]:
            n=counts.get(kind,0); out+=_t('gt642', title, fmt(n), min(n, LOCAL_LIMIT))
            if n: out+=point_table(kind)
        out+='</details>'
    return out+_t('gt644')


def html_report(results,local=False,errors=None):
    sections=[]
    global_cols=[('produit',_t('gt645')),('nb_pixels',_t('gt646')),('nodata_zone',_t('gt647')),('couverture_pct',_t('gt648')),('surface_ha',_t('gt649')),('min_m','Min (m)'),('max_m','Max (m)'),('moyenne_m',_t('gt650')),('mediane_m',_t('gt651')),('ecart_type_m',_t('gt238'))]
    names={'DTM':_t('gt652'),'DSM':_t('gt653'),'nDSM':_t('gt654')}
    lead=[]
    for s,classes,hist,colors in results:
        role=s['produit']; key='pct_surface_valide' if s['surface_ha'] is not None else 'pct_pixels_valides'
        coverage=s['couverture_pct']; surf=s['surface_ha']; area_label=_t('gt655') if key=='pct_surface_valide' else _t('gt656')
        if role == 'nDSM':
            area_label = _t('area_height' if key == 'pct_surface_valide' else 'pixel_height')
        scope=_t('gt657') if local else _t('gt658')
        cov=_t('gt659') if coverage is None else _t('gt660', fmt(coverage), scope, fmt(s['nodata_zone']))
        if surf is not None: cov+=_t('gt661', fmt(surf / 100), fmt(surf))
        lead.append(f'<p><b>{escape(role)}</b> — {cov}</p>')
        cols=[('classe',_t('gt229')),('nb_pixels','Pixels')]+([('nb_polygones',_t('gt230'))] if any('nb_polygones' in r for r in classes) else [])+[('surface_ha',_t('gt232')),('pct_pixels_valides','% pixels'),('pct_surface_valide',_t('gt234')),('min_m','Min (m)'),('max_m','Max (m)'),('moyenne_m',_t('gt237')),('ecart_type_m',_t('gt238'))]
        if role != 'nDSM':
            labels = {'min_m': _t('altmin'), 'max_m': _t('altmax'), 'moyenne_m': _t('altmean')}
            cols = [(k, labels.get(k, label)) for k, label in cols]
        details=[('amplitude_m',_t('gt663') if role=='DTM' else _t('gt664') if role=='DSM' else _t('gt665')),('p05_m','P05'),('p25_m','P25'),('mediane_m','P50'),('p75_m','P75'),('p95_m','P95')]
        active=[(r,c) for r,c in zip(classes,colors) if r['nb_pixels']>0]
        graph=bars([r for r,c in active],[c for r,c in active],key)
        readable_hist=[dict(r,classe=f'{fmt(r["borne_inf_m"])} – {fmt(r["borne_sup_m"])} m') for r in hist]
        section=_t('gt671', names[role], analysis_text(s, classes), area_label)+graph
        section+=points_html(s)
        if role=='DTM': section+=_t('gt672')+(_t('gt602') if key=='pct_surface_valide' else _t('gt603'))+_t('gt673')+hypsometry(hist,s)
        section+=_t('gt674')+table([s],details)+_t('gt675', fmt(s['methode_quantiles']), fmt(s['effectif_quantiles']), fmt(s['methode_surface']), fmt(s['reference_couverture']), fmt(s['source']))+table(classes,cols)+_t('gt676')+bars(readable_hist,['#18776b']*len(hist),'pct_pixels_valides')+'</details>'
        sections.append(section+'</section>')
    warning='' if not errors else _t('gt679')+ '<br>'.join(escape(e) for e in errors)+'</p>'
    return _t('gt681')+''.join(lead)+_t('gt682')+table([r[0] for r in results],global_cols)+'''</details></section>'''+warning+''.join(sections)+_t('gt684')+(_t('gt685') if local else 'Source : Google GEM-15 v1.1 — This dataset is produced by Google. CC BY 4.0.')+'</footer></main></body></html>'


def write_reports(paths,folder,local=False,polygon_counts=None,progress=None,points_out=None):
    from osgeo import gdal
    folder=Path(folder); report=folder/export_name('acquisition', '.json'); zone=None
    if not local:
        if not report.exists():
            # Support a previously acquired folder after a language change.
            from .export_names import acquisition_files
            report = next((folder/n for n in acquisition_files() if (folder/n).is_file()), report)
        zone=json.loads(report.read_text(encoding='utf-8'))['pixels_zone']
    results=[]; errors=[]
    for i,(role,path) in enumerate(paths.items()):
        ds=None
        try:
            ds=gdal.Open(str(path),gdal.GA_ReadOnly)
            if ds is None: raise RuntimeError(_t('gt688'))
            results.append(describe(ds,role,zone,polygon_counts,lambda f:progress((i+f)/len(paths),role) if progress else None))
        except Exception as e:
            if str(e)==_t('gt450'): raise
            errors.append(role+' : '+str(e))
        finally: ds=None
    if not results: raise RuntimeError('; '.join(errors))
    targets=[folder/export_name('stats', '.csv'),folder/export_name('stats', '.html')]; temps=[p.with_suffix(p.suffix+'.tmp') for p in targets]; published=[]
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
