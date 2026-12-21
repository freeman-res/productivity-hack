"""Build the municipal crop panel. Usage: python prepare_dataset.py [--refresh].
No raw inputs are modified. See prepared/README.md for scope and assumptions.
"""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/'.geo_lib'))
import re, json, hashlib, argparse, struct
from collections import Counter
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.spatial import cKDTree
import shapely
import shapefile
import requests

D = ROOT/'datasets'
A = ROOT/'analysis'
OUT = ROOT/'prepared'
CACHE = OUT/'cache'
TULA = 'Тульская область'
SOURCE = 'https://raw.githubusercontent.com/NickyX3/russia_settlements/main/settlements.csv'
GEO = D/'07_geography/raw/settlements.csv'
SOIL = D/'06_soils/raw'
WEATHER = D/'01_weather/daily_weather.parquet'
KEY = ['oktmo_stable','kultur','year']
R = 6371.0088
LIMIT = 100.0

def ensure_geo():
    if not GEO.exists():
        r=requests.get(SOURCE,timeout=(15,180))
        r.raise_for_status()
        assert b'latitude_dd' in r.content[:500] and len(r.content)>10_000_000
        GEO.parent.mkdir(parents=True,exist_ok=True)
        GEO.write_bytes(r.content)

def read_targets():
    path=A/'screened_yields.parquet'
    source=D/'02_harvest/municipal_crop_statistics.parquet'
    if not path.exists() or path.stat().st_mtime_ns<source.stat().st_mtime_ns:
        from analyze_data import harvest
        harvest()
    x=pd.read_parquet(path)
    assert not x.duplicated(KEY).any() and x[KEY].notna().all().all()
    assert x.oktmo.str.fullmatch('[0-9]{5}000').all()
    assert np.allclose(x.indicator_value/10,x.yield_t_ha)
    return x[['region_name','municipality','oktmo',*KEY,'yield_t_ha','gross_t','sown_ha','area_warning']].sort_values(KEY).reset_index(drop=True)

def sphere(lat,lon):
    a,b=np.radians(np.asarray(lat)),np.radians(np.asarray(lon))
    return np.column_stack((np.cos(a)*np.cos(b),np.cos(a)*np.sin(b),np.sin(a)))

def kms(chord):
    return 2*R*np.arcsin(np.minimum(chord/2,1.))

def settlements():
    g=pd.read_csv(GEO,sep=';',dtype=str)
    g=g.loc[g.oktmo.str.fullmatch(r'(?:[0-9]{8}|[0-9]{11})',na=False)].copy()
    g['geo_code']=g.oktmo.str[:5]+'000'
    g['lat']=pd.to_numeric(g.latitude_dd,errors='coerce')
    g['lon']=pd.to_numeric(g.longitude_dd,errors='coerce')
    g=g[g.lat.between(40,82)&(g.lon.between(18,180)|g.lon.between(-180,-168))].copy()
    g['lon']=g.lon%360
    g=g.drop_duplicates(['geo_code','lat','lon']).reset_index(drop=True)
    by=g.groupby('geo_code')
    center=by[['lat','lon']].transform('median')
    dist=kms(np.linalg.norm(sphere(g.lat,g.lon)-sphere(center.lat,center.lon),axis=1))
    # Robust rejection of isolated coordinate errors, not an administrative radius.
    radii=pd.Series(dist).groupby(g.geo_code).transform('median')
    g=g[dist<=np.maximum(50,5*radii)].copy().reset_index(drop=True)
    return g

def overlay(g):
    """Point in polygon, including holes with even/odd ring parity, WGS84."""
    p=next(SOIL.rglob('*.shp'))
    assert 'WGS_1984' in p.with_suffix('.prj').read_text()
    reader=shapefile.Reader(str(p))
    x=g.lon.to_numpy()
    y=g.lat.to_numpy()
    order=np.argsort(y)
    lat=y[order]
    hits=np.full(len(g),-1,dtype=np.int32)
    attrs=[]
    # Map sequential SHP records to the corresponding DBF rows. Read arrays
    # directly, avoiding millions of Python tuples for vertices.
    with p.open('rb') as f:
        f.seek(100)
        while head:=f.read(8):
            idx,words=struct.unpack('>2i',head)
            data=f.read(words*2)
            kind,l,b,r,t,nrings,npts=struct.unpack_from('<i4d2i',data)
            assert kind==5 and idx==len(attrs)+1
            attrs.append(reader.record(idx-1).as_dict())
            ids=order[np.searchsorted(lat,b):np.searchsorted(lat,t,side='right')]
            ids=ids[(x[ids]>=l)&(x[ids]<=r)]
            if not len(ids): continue
            start=np.frombuffer(data,dtype='<i4',count=nrings,offset=44)
            points=np.frombuffer(data,dtype='<f8',count=npts*2,offset=44+nrings*4).reshape(-1,2)
            inside=np.zeros(len(ids),bool)
            for u,v in zip(start,[*start[1:],npts]):
                if v-u>=4:
                    inside ^= shapely.contains_xy(shapely.Polygon(points[u:v]),x[ids],y[ids])
            on=ids[inside]
            hits[on]=np.where(hits[on]==-1,idx-1,-2)
    assert len(attrs)==len(reader)
    reader.close()
    info=pd.DataFrame(attrs).replace(-9999,np.nan)
    g=g.copy()
    g['soil_id']=info.SOIL0.reindex(hits).to_numpy()
    g['parent_id']=info.PARENT1.reindex(hits).to_numpy()
    g.loc[g.soil_id.isin([303,304,305,306,307]),['soil_id','parent_id']]=np.nan
    print('Settlement sites / with soil:',len(g),g.soil_id.count(),flush=True)
    return g

def mode(s):
    v=s.dropna().mode()
    return v.iloc[0] if len(v) else None

def soil_reference():
    legend=pd.read_excel(next(SOIL.rglob('*5_legend*.xls')))
    parents=pd.read_excel(next(SOIL.rglob('*parent_legend*.xls')))
    cols=['SOIL_ID','CardID','SMPTOP','SMPBOT','PHH2O','ORGMAT']
    data=pd.read_excel(SOIL/'soil_data.xls',usecols=cols).apply(pd.to_numeric,errors='coerce')
    data=data[data.SMPTOP.between(0,20,inclusive='left') & data.SMPBOT.gt(data.SMPTOP)].copy()
    data['PHH2O']=data.PHH2O.where(data.PHH2O.between(1,14))
    data['ORGMAT']=data.ORGMAT.where(data.ORGMAT.between(0,100))
    card=data.groupby(['SOIL_ID','CardID'])[['PHH2O','ORGMAT']].median()
    ref=card.groupby('SOIL_ID').agg(ref_ph_water=('PHH2O','median'),ref_ph_n=('PHH2O','count'),ref_humus=('ORGMAT','median'),ref_humus_n=('ORGMAT','count'))
    # A reference value by soil class, never a measurement on a field.
    for name in ['ph','humus']:
        ref.loc[ref['ref_'+name+'_n']<3,'ref_ph_water' if name=='ph' else 'ref_humus']=np.nan
    legend=legend.set_index('SOIL_ID')[['Descript','Zone']].rename(columns={'Descript':'soil_type','Zone':'soil_zone'}).join(ref)
    return legend,parents.set_index('PARENT_ID').Name

def aggregate_geo(g):
    group=g.groupby('geo_code')
    z=group.agg(geo_lat=('lat','median'),geo_lon=('lon','median'),geo_points=('lat','size'),
                geo_name=('municipality',mode),geo_region=('region','first'),soil_points=('soil_id','count'),
                soil_id=('soil_id',mode))
    z['geo_lon']=((z.geo_lon+180)%360)-180
    selected=g[g.soil_id.eq(g.geo_code.map(z.soil_id))].groupby('geo_code')
    z['soil_mode_share']=selected.size()/z.soil_points
    z['parent_id']=selected.parent_id.agg(mode)
    z['soil_tied']=group.soil_id.agg(lambda s:len(s.mode())>1)
    z['soil_weak']=(z.soil_points<3)|(z.soil_mode_share.fillna(0)<0.5)|z.soil_tied
    z.loc[z.soil_tied,['soil_id','parent_id']]=np.nan
    legend,parents=soil_reference()
    z['soil_parent']=z.parent_id.map(parents)
    return z.join(legend,on='soil_id').reset_index()

def resolve(x,z):
    # Prefer the code observed in the given year. Allow a documented alias 
    # through the stable code only if the reference has one candidate.
    pairs=x[['oktmo','oktmo_stable']].drop_duplicates()
    assert not pairs.oktmo.duplicated().any()
    available=set(z.geo_code)
    aliases=pairs.groupby('oktmo_stable').oktmo.agg(set)
    mapping={}
    for o,k in pairs.itertuples(index=False,name=None):
        options=(aliases[k]|{k})&available
        if o in options: mapping[o]=(o,'observed_code')
        elif len(options)==1: mapping[o]=(next(iter(options)),'stable_alias')
        else: mapping[o]=(None,'no_unique_match')
    x=x.copy()
    x['geo_code']=x.oktmo.map({k:v[0] for k,v in mapping.items()})
    x['geo_method']=x.oktmo.map({k:v[1] for k,v in mapping.items()})
    assert all(o[:2]==a[:2] for o,(a,_) in mapping.items() if a)
    linked=x.merge(z,on='geo_code',how='left',validate='m:1')
    linked['geo_shared']=linked.groupby('geo_code').oktmo_stable.transform('nunique').gt(1)
    return linked

def weather_sites():
    # Keep one full April–August season per site, with no interpolation.
    cols=['source','date','lat','lon','temperature','precipitation','station_id','city']
    parts=[]
    for batch in pq.ParquetFile(WEATHER).iter_batches(250000,columns=cols):
        b=batch.to_pandas(date_as_object=False)
        b=b[b.date.dt.month.between(4,8)&b.date.dt.year.ge(2001)&b.lat.notna()&b.lon.notna()].copy()
        b['site']=b.city.fillna(b.station_id)
        b['wx_source']=np.where(b.city.notna(),'city_434','RusWeather-GF')
        parts.append(b[['wx_source','site','lat','lon','date','temperature','precipitation']])
    w=pd.concat(parts,ignore_index=True)
    loc=['wx_source','site']
    assert not w[loc+['lat','lon']].drop_duplicates().duplicated(loc).any()
    w['year']=w.date.dt.year
    w['month']=w.date.dt.month
    w['ok']=w.temperature.between(-90,60)&w.precipitation.between(0,1000)
    w['dry']=w.precipitation<1
    w['hot']=w.temperature>=25
    w['gdd']=(w.temperature-5).clip(lower=0)
    grp=loc+['year']
    a=w.groupby(grp).agg(wx_lat=('lat','first'),wx_lon=('lon','first'),days=('date','nunique'),
         rows=('date','size'),valid=('ok','sum'),temp_c=('temperature','mean'),
         rain_mm=('precipitation','sum'),dry_days=('dry','sum'),hot_days=('hot','sum'),
         gdd5=('gdd','sum'),max_rain_mm=('precipitation','max'))
    a=a[a.days.eq(153)&a.rows.eq(153)&a.valid.eq(153)].drop(columns=['rows','valid','days'])
    monthly=w.groupby(grp+['month']).agg(temp_c=('temperature','mean'),rain_mm=('precipitation','sum')).unstack()
    monthly.columns=[f'{v}_{m:02}' for v,m in monthly.columns]
    # Identify repeated 153-day series even if the city labels differ.
    ordered=w.sort_values(grp+['date'])
    vals=ordered[['temperature','precipitation']].to_numpy(dtype='<f8')
    digests={k:hashlib.sha256(vals[ix].tobytes()).hexdigest()[:24]
             for k,ix in ordered.groupby(grp,sort=False).indices.items() if len(ix)==153}
    a['weather_series_id']=[digests[k] for k in a.index]
    return a.join(monthly).reset_index()

def match_weather(sites,z,years):
    # Rebuild nearest-site search for each year to account for source availability.
    result=[]
    coords=sphere(z.geo_lat,z.geo_lon)
    for yr in years:
        pool=sites[sites.year.eq(yr)].reset_index(drop=True)
        if pool.empty: continue
        tree=cKDTree(sphere(pool.wx_lat,pool.wx_lon))
        dist,idx=tree.query(coords)
        v=pool.iloc[idx].reset_index(drop=True).copy()
        v['geo_code']=z.geo_code.to_numpy()
        v['nearest_km']=kms(dist)
        result.append(v)
    u=pd.concat(result,ignore_index=True).sort_values(['geo_code','year']).reset_index(drop=True)
    valid=u.nearest_km.le(LIMIT)
    fields=[c for c in sites if c not in ['wx_source','site','year','wx_lat','wx_lon','weather_series_id']]
    u.loc[~valid,fields+['wx_source','site','wx_lat','wx_lon','weather_series_id']]=np.nan
    # Carry weather from strictly preceding calendar years, even without crop data.
    history=[]
    for k,g in u.groupby('geo_code',sort=False):
        z0=g.set_index('year')[fields].reindex(years)
        prior=z0.shift(1)
        means=prior.rolling(5,min_periods=3).mean().add_prefix('prior5_')
        means['prior5_seasons']=prior.temp_c.rolling(5,min_periods=1).count().fillna(0)
        means['geo_code']=k
        history.append(means.rename_axis('year').reset_index())
    a=pd.concat(history,ignore_index=True)
    u=u.rename(columns={f:'observed_'+f for f in fields})
    return u.merge(a,on=['year','geo_code'],how='outer',validate='1:1')

def annual_only(x):
    p=D/'02_harvest/municipal_crop_statistics.parquet'
    annual='Значение показателя за год'
    test=pd.read_parquet(p,columns=['oktmo','year','kultur','indicator_period','indicator_code'],
        filters=[('indicator_period','!=',annual),('kategor','=','Хозяйства всех категорий'),
                 ('kultur','in',list(x.kultur.unique()))])
    k=['oktmo','year','kultur']
    for code,col in [('Y48007025','yield_t_ha'),('Y48007018','sown_ha'),('Y48007019','gross_t')]:
        bad=test.loc[test.indicator_code.eq(code),k]
        mask=pd.MultiIndex.from_frame(x[k]).isin(pd.MultiIndex.from_frame(bad))
        if col=='yield_t_ha':
            x.loc[mask].to_csv(OUT/'review_nonannual.csv',index=False,encoding='utf-8-sig')
            x=x[~mask].copy()
        else: x.loc[mask,col]=np.nan
    return x.reset_index(drop=True)

def fertilizers():
    # All agricultural organisations, all crops. No division by a single crop's area.
    keys=['oktmo_stable','year']
    period='Значение показателя за год'
    area=pd.read_parquet(D/'02_harvest/municipal_crop_statistics.parquet',
        filters=[('indicator_code','=','Y48007018'),('kultur','=','Вся посевная площадь'),
        ('kategor','=','Сельскохозяйственные организации (все сельхозорганизации)'),
        ('comment','=','CD'),('indicator_period','=',period),('indicator_unit','=','Гектар')])
    area=area[area.mun_level.str.contains('верхнего уровня',na=False)]
    area=area[~area.duplicated(keys,keep=False)&area.indicator_value.between(0.01,2_000_000)]
    result=area[keys+['indicator_value']].rename(columns={'indicator_value':'org_area_ha'})
    for name,prefix,unit,mult in [('mineral','Центнер (','kg',100),('organic','Тонна,','t',1)]:
        path,=(D/'05_fertilizers/municipal').glob(name+'_*.parquet')
        b=pd.read_parquet(path)
        assert b.indicator_unit.str.startswith(prefix).all()
        b['year']=pd.to_numeric(b.year).astype(int)
        field=name+'_'+unit
        b[field]=pd.to_numeric(b.indicator_value,errors='coerce')*mult
        b=b[b.mun_level.str.contains('верхнего уровня',na=False)&b.comment.eq('CD')&b.indicator_period.eq(period)]
        b=b[~b.duplicated(keys,keep=False)&b[field].ge(0)&b[field].lt(999999999*mult)]
        result=result.merge(b[keys+[field]],on=keys,how='outer',validate='1:1')
        rate=result[field]/result.org_area_ha
        high=1000 if name=='mineral' else 150
        result[field+'_ha']=rate.where(rate.between(0,high))
        result[field+'_ha_outlier']=rate.notna()&~rate.between(0,high)
    return result

def add_history(x):
    frame=x[KEY+['yield_t_ha']].copy()
    for i in [1,2,3]:
        t=frame.rename(columns={'yield_t_ha':f'yield_lag{i}'})
        t['year']=t.year+i
        x=x.merge(t,on=KEY,how='left',validate='1:1')
    cols=['yield_lag1','yield_lag2','yield_lag3']
    x['yield_prior3_n']=x[cols].count(axis=1)
    x['yield_prior3_mean']=x[cols].mean(axis=1).where(x.yield_prior3_n>=2)
    return x

def csv(t,name):
    t.to_csv(OUT/name,index=False,encoding='utf-8-sig')

def coverage(t):
    m=t.observed_mineral_kg_ha.notna()
    o=t.observed_organic_t_ha.notna()
    soil=t.soil_id.notna()
    wx=t.observed_temp_c.notna()
    return dict(rows=len(t),municipalities=t.oktmo_stable.nunique(),coordinates=t.geo_lat.count(),
                weather=wx.sum(),weather_le50=t.nearest_km.le(50).sum(),soil=soil.sum(),
                stronger_soil=(soil&t.soil_weak.eq(False)).sum(),mineral=m.sum(),organic=o.sum(),
                all_four=(wx&soil&(m|o)).sum(),both_fertilizers=(wx&soil&m&o).sum(),
                prior_weather=t.prior5_temp_c.count(),prev_mineral=t.prev_mineral_kg_ha.count(),
                prior_yield=t.yield_prior3_mean.count(),distinct_weather_sites=t.site.nunique(),
                weather_series=t.weather_series_id.nunique(),
                preseason_four=(t.prior5_temp_c.notna()&soil&(t.prev_mineral_kg_ha.notna()|t.prev_organic_t_ha.notna())).sum())

def validate(x,t,w):
    assert len(x)==len(t) and not t.duplicated(KEY).any()
    assert t[KEY].equals(x[KEY])
    assert np.isfinite(t.select_dtypes('number').to_numpy(dtype=float,na_value=np.nan)[~t.select_dtypes('number').isna().to_numpy()]).all()
    assert t.observed_temp_c.notna().equals(t.nearest_km.le(LIMIT))
    assert t.observed_rain_mm.notna().equals(t.observed_temp_c.notna())
    assert t.geo_lat.notna().equals(t.geo_lon.notna())
    assert t.soil_id.notna().equals(t.soil_type.notna())
    assert t.loc[t.soil_tied.eq(True),'soil_id'].isna().all()
    for col in ['observed_mineral_kg_ha','observed_organic_t_ha']:
        ok=t[col].notna()
        assert np.allclose(t.loc[ok,col]*t.loc[ok,'observed_org_area_ha'],t.loc[ok,col[:-3]])
    for offset in range(1,4):
        lag=t[KEY].copy()
        lag.year-=offset
        expected=x.set_index(KEY).yield_t_ha.reindex(pd.MultiIndex.from_frame(lag))
        assert np.allclose(expected,t[f'yield_lag{offset}'],equal_nan=True)
    for code,yr,val in t[t.prior5_temp_c.notna()].sample(min(25,t.prior5_temp_c.count()),random_state=42)[['geo_code','year','prior5_temp_c']].itertuples(index=False,name=None):
        h=w[(w.geo_code==code)&w.year.between(yr-5,yr-1)].observed_temp_c
        assert h.count()>=3 and np.isclose(h.mean(),val)

def export(t):
    static=['year','region_name','kultur','oktmo_stable','geo_lat','geo_lon','geo_points','geo_shared',
            'soil_type','soil_zone','soil_parent','soil_mode_share','soil_points','soil_weak',
            'ref_ph_water','ref_humus','ref_ph_n','ref_humus_n']
    features=static+[c for c in t if c.startswith(('prior5_','yield_lag','yield_prior3_'))]+['prev_mineral_kg_ha','prev_organic_t_ha']
    assert len(set(features))==len(features)
    assert not any(c.startswith('observed_') or c in ['yield_t_ha','gross_t','sown_ha','area_warning','nearest_km'] for c in features)
    t.to_parquet(OUT/'master_dataset.parquet',index=False,compression='zstd')
    t[features+['yield_t_ha']].to_parquet(OUT/'preseason_dataset.parquet',index=False,compression='zstd')
    (OUT/'preseason_features.json').write_text(json.dumps(features,ensure_ascii=False,indent=2),encoding='utf-8')
    v=t[t.region_name.eq(TULA)]
    csv(v,'tula_dataset.csv')
    example=v[v.year.eq(2025)&(((v.oktmo=='70624000')&(v.kultur=='Пшеница яровая'))|
                              ((v.oktmo=='70628000')&(v.kultur=='Картофель')))]
    csv(example[['year','municipality','kultur','soil_type','soil_mode_share','site','nearest_km',
                 'prev_mineral_kg_ha','yield_prior3_mean','observed_temp_c','observed_rain_mm','yield_t_ha']],
        'demo_2025.csv')
    csv(t[['region_name','municipality','oktmo','oktmo_stable','geo_code','geo_method','geo_shared','geo_name','geo_region',
           'geo_lat','geo_lon','geo_points','soil_type','soil_points','soil_mode_share','soil_weak']].drop_duplicates(),'municipality_crosswalk.csv')
    csv(t.loc[t.geo_code.isna()|t.geo_shared|t.geo_method.ne('observed_code'),
         ['region_name','municipality','oktmo','oktmo_stable','geo_code','geo_method','geo_shared','geo_name']].drop_duplicates(),'review_geography.csv')
    csv(pd.DataFrame([{'field':c,'dtype':str(t[c].dtype),'null_count':t[c].isna().sum(),
                       'not_null_pct':t[c].notna().mean()*100,'preseason_input':c in features} for c in t]),'fields.csv')
    rows=[]
    for label,q in [('Russia',t),('Tula',v)]:
        rows.append(dict(area=label,crop='all',year='all',**coverage(q)))
        for crop,u in q.groupby('kultur'):
            rows.append(dict(area=label,crop=crop,year='all',**coverage(u)))
            for year,g in u.groupby('year'):
                rows.append(dict(area=label,crop=crop,year=year,**coverage(g)))
    csv(pd.DataFrame(rows),'coverage.csv')
    csv(pd.DataFrame([dict(region=reg,**coverage(q)) for reg,q in t.groupby('region_name')]),'region_coverage.csv')
    for name in ['master_dataset','preseason_dataset']:
        check=pd.read_parquet(OUT/(name+'.parquet'))
        assert check[KEY].equals(t[KEY]) and np.allclose(check.yield_t_ha,t.yield_t_ha)
    print('Master:',t.shape,'preseason inputs:',len(features),flush=True)
    for row in rows:
        if row['crop']=='all':print(row,flush=True)

def cached(name,inputs,fn,refresh):
    dest=CACHE/(name+'.parquet')
    meta=dest.with_suffix('.json')
    stamp={str(p.relative_to(ROOT)):[p.stat().st_size,p.stat().st_mtime_ns] for p in inputs}
    stamp['pipeline_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if not refresh and dest.exists() and meta.exists() and json.loads(meta.read_text(encoding='utf8'))==stamp:
        return pd.read_parquet(dest)
    data=fn()
    data.to_parquet(dest,index=False,compression='zstd')
    meta.write_text(json.dumps(stamp,ensure_ascii=False),encoding='utf8')
    return data

def main(refresh=False):
    CACHE.mkdir(parents=True,exist_ok=True)
    ensure_geo()
    x=annual_only(read_targets())
    print('Annual targets:',len(x),flush=True)
    soil_inputs=[GEO,*sorted(p for p in SOIL.rglob('*') if p.suffix in ['.shp','.dbf','.shx','.prj'])]
    g=cached('point_soils',soil_inputs,lambda:overlay(settlements()),refresh)
    z=aggregate_geo(g)
    z.to_parquet(OUT/'municipal_geography.parquet',index=False)
    y=resolve(x,z)
    print('Matched geography:',y.geo_lat.count(),flush=True)
    s=cached('weather_seasons',[WEATHER],weather_sites,refresh)
    w=match_weather(s,z,range(x.year.min()-5,x.year.max()+1))
    t=y.merge(w,on=['geo_code','year'],validate='m:1',how='left')
    t=add_fertilizers(add_history(t))
    validate(x,t,w)
    export(t)
    (OUT/'geo_source.json').write_text(json.dumps(dict(url=SOURCE,sha256=hashlib.sha256(GEO.read_bytes()).hexdigest(),
        source='Минздрав РФ, АНО ЦПУР, NickyX3/russia_settlements',license='CC BY-NC-SA',
        changes='Filtered invalid coordinates, deduplicated and aggregated sites by municipal OKTMO, joined soil and weather'),ensure_ascii=False,indent=2),encoding='utf8')

def add_fertilizers(x):
    f=fertilizers()
    k=['oktmo_stable','year']
    for lag,prefix in [(0,'observed_'),(1,'prev_')]:
        a=f.rename(columns={s:prefix+s for s in f if s not in k}).copy()
        a['year']=a.year+lag
        x=x.merge(a,on=k,how='left',validate='m:1')
    return x

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh',action='store_true',help='Recompute point overlays and weather summaries')
    main(parser.parse_args().refresh)
