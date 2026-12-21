"""Run python analyze_data.py. Reads datasets/ and writes analysis/ only."""
from pathlib import Path
import struct, zipfile, re, json
from collections import Counter
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
D = ROOT/'datasets'
O = ROOT/'analysis'
O.mkdir(exist_ok=True)
CROPS = ['Картофель','Пшеница яровая']
REG = 'Тульская область'
KEY = ['region_name','oktmo_stable','kultur','year']
CITIES = dict(zip(['70701000','70706000','70608000','70724000','70648000','70644000'],
                  ['Tula','Aleksin','Bogoroditsk','Novomoskovsk','Shchyokino','Uzlovaya']))
def save(x,name):
    x.to_csv(O/(name+'.csv'),encoding='utf-8-sig',index=False)
def file(name):
    p, = D.glob('*/'+name+'.parquet')
    return p

def inventory():
    rows=[]; fields=[]; sheets=[]
    for p in sorted(D.rglob('*')):
        if not p.is_file(): continue
        rel=p.relative_to(D).as_posix()
        ext=p.suffix.lower()
        info=dict(path=rel,bytes=p.stat().st_size,format=ext,status='listed')
        try:
            if ext=='.partial':
                raise RuntimeError('Unfinished import')
            elif ext=='.parquet' and 'cybench' in p.parts:
                q=pq.ParquetFile(p)
                n=q.metadata.num_rows
                for j,field in enumerate(q.schema_arrow):
                    stats=[q.metadata.row_group(r).column(j).statistics for r in range(q.num_row_groups)]
                    nulls=sum(s.null_count for s in stats) if all(s and s.has_null_count for s in stats) else None
                    fields.append([rel,field.name,str(field.type),n,nulls])
                parts=set()
                for b in q.iter_batches(250000,columns=['archive_member']):
                    parts.update(b.column(0).unique().to_pylist())
                info.update(rows=n,columns=len(q.schema_arrow),status='cybench_metadata',members=len(parts))
            elif ext=='.zip':
                with zipfile.ZipFile(p) as z:
                    info.update(members=len(z.filelist),status='zip_directory')
            elif ext=='.parquet':
                q=pq.ParquetFile(p)
                n=0; missing=Counter()
                for b in q.iter_batches(100000):
                    n+=len(b)
                    missing.update({k:v.null_count for k,v in zip(b.schema.names,b.columns)})
                assert n==q.metadata.num_rows
                for field in q.schema_arrow:
                    fields.append([rel,field.name,str(field.type),n,missing[field.name]])
                info.update(rows=n,columns=len(q.schema_arrow),status='read')
            elif ext=='.csv':
                with p.open(encoding='utf-8-sig') as f: head=f.readline()
                n=0
                for b in pd.read_csv(p,sep=';' if ';' in head else ',',chunksize=100000,low_memory=False):
                    n+=len(b)
                info.update(rows=n,columns=len(b.columns),status='read',duplicate_header='Отсортировать' in head)
            elif ext=='.xlsx':
                with zipfile.ZipFile(p) as z:
                    assert z.testzip() is None
                    for k in z.namelist():
                        if re.fullmatch(r'xl/worksheets/sheet[0-9]+.xml',k):
                            xml=z.read(k)
                            sheets.append([rel,k,xml.count(b'<row '),xml.count(b'<f>')])
                info['status']='xlsx_structure'
            elif ext in ['.shp','.shx']:
                with p.open('rb') as f: h=f.read(100)
                assert struct.unpack_from('>I',h)[0]==9994 and struct.unpack_from('>I',h,24)[0]*2==p.stat().st_size
                if ext=='.shp':
                    assert all(p.with_suffix(t).exists() for t in ['.dbf','.shx'])
                    info['projection']=p.with_suffix('.prj').exists()
                info['status']='shape_header'
            elif ext=='.dbf':
                with p.open('rb') as f: info['rows']=struct.unpack_from('<I',f.read(8),4)[0]
                info['status']='dbf_header'
            elif ext in ['.pdf','.xls','.doc']:
                with p.open('rb') as f: h=f.read(8)
                assert h.startswith(b'%PDF' if ext=='.pdf' else bytes.fromhex('d0cf11e0'))
                info['status']='signature_only'
            elif ext=='.json':
                json.loads(p.read_bytes());info['status']='read'
        except Exception as exc:
            info.update(status='error',error=str(exc))
        rows.append(info)
    t=pd.DataFrame(rows)
    save(t,'inventory')
    save(pd.DataFrame(fields,columns=['path','field','type','rows','nulls']),'parquet_fields')
    save(pd.DataFrame(sheets,columns=['path','sheet_xml','rows','formulas']),'workbooks')
    print('Inventory',t.status.value_counts().to_dict(),flush=True)

def harvest():
    p=file('municipal_crop_statistics')
    chunks=[]; totals=[]
    cols=KEY+['indicator_code','indicator_value','indicator_unit','kategor','mun_level','municipality','oktmo','comment']
    for batch in pq.ParquetFile(p).iter_batches(150000,columns=cols):
        b=batch.to_pandas()
        totals.append(b.groupby(['indicator_code','indicator_unit','year','kategor','kultur'],dropna=False).indicator_value.agg(['size','count']))
        chunks.append(b[b.kategor.eq('Хозяйства всех категорий') & b.kultur.isin(CROPS)].copy())
    a=pd.concat(totals).groupby(level=list(range(5)),dropna=False).sum().reset_index()
    save(a,'crop_coverage')
    z=pd.concat(chunks,ignore_index=True)
    y=z[z.indicator_code.eq('Y48007025')].copy()
    y['yield_t_ha']=y.indicator_value/10
    # Screening limits are assumptions, not biological maxima. Never change raw data.
    checks={
        'level':~y.mun_level.str.contains('верхнего уровня',na=False),
        'unit':~y.indicator_unit.eq('Центнер с гектара убранной площади'),
        'missing':y.indicator_value.isna(),
        'flag':~y.comment.eq('CD'),
        'id':~y.oktmo_stable.str.fullmatch('[0-9]+',na=False),
        'range':(y.yield_t_ha<=0)|(y.yield_t_ha>y.kultur.map(dict(zip(CROPS,[100,12]))))}
    y['reason']=np.select(list(checks.values()),list(checks),default='ok')
    ok=y.reason.eq('ok')
    y.loc[y[ok].loc[lambda t:t.duplicated(KEY,keep=False)].index,'reason']='ambiguous_key'
    save(y[y.reason.ne('ok')],'review_yields')
    save(y.groupby(['kultur','reason']).size().reset_index(name='rows'),'screening')
    x=y[y.reason.eq('ok')].copy()
    for code,name,unit in [('Y48007018','sown_ha','Гектар'),('Y48007019','gross_centners','Центнер (')]:
        u=z[z.indicator_code.eq(code)&z.comment.eq('CD')&z.indicator_unit.str.startswith(unit,na=False)&z.mun_level.str.contains('верхнего уровня',na=False)]
        u=u[~u.duplicated(KEY,keep=False)]
        x=x.merge(u[KEY+['indicator_value']].rename(columns={'indicator_value':name}),how='left',on=KEY,validate='1:1')
    x['gross_t']=x.gross_centners/10
    x['implied_harvested_ha']=x.gross_t/x.yield_t_ha
    x['area_warning']=x.implied_harvested_ha>x.sown_ha*1.1+1
    x=x.sort_values(KEY)
    x.to_parquet(O/'screened_yields.parquet',index=False)
    for name,keys in [('regions',['region_name','kultur']),('region_year',['region_name','year','kultur']),('national_year',['year','kultur'])]:
        save(x.groupby(keys).agg(n=('year','size'),districts=('oktmo_stable','nunique'),median_t_ha=('yield_t_ha','median'),mean_t_ha=('yield_t_ha','mean'),min_t_ha=('yield_t_ha','min'),max_t_ha=('yield_t_ha','max'),area_count=('sown_ha','count'),gross_count=('gross_t','count'),area_warnings=('area_warning','sum')).reset_index(),name)
    t=x[x.region_name.eq(REG)].copy()
    save(t,'tula_yields')
    print('Screening',y.reason.value_counts().to_dict(),'Tula',len(t),flush=True)
    return x

def weather(x):
    chunks=[]
    for b in pq.ParquetFile(file('daily_weather')).iter_batches(300000,columns=['source','city','station_id','date','temperature','precipitation']):
        t=b.to_pandas(date_as_object=False)
        t['site']=t.city.fillna(t.station_id)
        t['year']=t.date.dt.year
        t['bad']=~(t.temperature.between(-90,60)&t.precipitation.between(0,1000))
        t['valid']=~t.bad & t.date.dt.month.between(4,8)
        t['heat']=t.temperature.where(t.valid)
        t['rain']=t.precipitation.where(t.valid)
        t['day']=t.date.dt.dayofyear
        keys=['source','site','year']
        chunks.append(t.groupby(keys,dropna=False).agg(rows=('date','size'),bad=('bad','sum'),valid=('valid','sum'),heat=('heat','sum'),rain=('rain','sum'),days=('day',set)))
    g=pd.concat(chunks).groupby(level=[0,1,2],dropna=False)
    q=g[['rows','bad','valid','heat','rain']].sum()
    q['duplicates']=q.rows-g.days.agg(lambda s:len(set.union(*s)))
    q=q.reset_index()
    ok=q.valid.eq(153)&q.duplicates.eq(0)
    q['complete']=ok
    q['temp_c']=(q.heat/153).where(ok)
    q['rain_mm']=q.rain.where(ok)
    save(q,'station_year')
    save(q.groupby('source').agg(sites=('site','nunique'),first=('year','min'),last=('year','max'),rows=('rows','sum'),duplicates=('duplicates','sum'),bad=('bad','sum'),seasons=('complete','sum')).reset_index(),'weather_summary')
    t=x[x.region_name.eq(REG)].copy()
    t['site']=t.oktmo_stable.map(CITIES)
    v=t.merge(q[ok&q.site.isin(CITIES.values())],on=['site','year'],validate='m:1')
    save(v,'tula_weather_pairs')
    annual=v.groupby(['kultur','year']).agg(n=('year','size'),yield_t_ha=('yield_t_ha','mean'),temp_c=('temp_c','mean'),rain_mm=('rain_mm','mean')).reset_index()
    save(annual,'tula_weather_year')
    save(annual.groupby('kultur')[['yield_t_ha','temp_c','rain_mm']].corr(method='spearman').reset_index(),'weather_correlations')
    print('Weather pairs',len(v),flush=True)

def baseline(x):
    # Three previous calendar years only, at least two observations.
    scores=[]; tests=[]
    for year in [2023,2024,2025]:
        train=x[x.year.between(year-3,year-1)]
        test=x[x.year.eq(year)].copy()
        k=KEY[:-1]
        local=train.groupby(k).yield_t_ha.agg(['mean','median','count']).reset_index()
        pred=test.merge(local,on=k,how='left',validate='1:1')
        regional=train.groupby(['region_name','kultur']).yield_t_ha.mean().rename('regional')
        pred=pred.join(regional,on=['region_name','kultur'])
        for area,sub in [('Russia',pred),('Tula',pred[pred.region_name.eq(REG)])]:
            for crop,part in sub.groupby('kultur'):
                v=part[part['count'].ge(2)]
                for model in ['regional','mean','median']:
                    err=v[model]-v.yield_t_ha
                    scores.append([area,year,crop,model,len(part),len(v),err.abs().mean(),np.sqrt((err**2).mean()),100*err.abs().sum()/v.yield_t_ha.sum(),err.mean()])
        tests.append(pred)
    save(pd.DataFrame(scores,columns='area year crop model total tested mae rmse wape_pct bias'.split()),'backtest')
    save(pd.concat(tests),'predictions')

def extras(x):
    summary=[]
    for p in sorted(D.glob('*/municipal/*.parquet')):
        t=pd.read_parquet(p)
        v=pd.to_numeric(t.indicator_value,errors='coerce')
        u=t[t.region_name.eq(REG)&v.notna()]
        summary.append([p.name,t.indicator_name.iloc[0],len(t),v.notna().sum(),t.year.min(),t.year.max(),len(u)])
        if 'fertilizers' in p.name:
            k=['region_name','oktmo_stable','year']
            f=t[v.notna()&t.comment.eq('CD')&t.mun_level.str.contains('верхнего уровня')].copy()
            f.year=f.year.astype(int)
            f=f[~f.duplicated(k,keep=False)]
            z=x.merge(f[k],how='left',on=k,indicator=True,validate='m:1')
            z['match']=z._merge.eq('both')
            save(z.groupby(['region_name','kultur']).match.agg(['size','sum']).reset_index(),p.stem+'_coverage')
    save(pd.DataFrame(summary,columns='file indicator rows numeric first last tula_numeric'.split()),'new_indicators')
    t=pd.read_csv(next(D.rglob('timiryazev_spring_wheat.csv')))
    save(t.groupby(['year','genotype']).yield_t_ha.agg(['count','mean','std']).reset_index(),'spring_wheat_trials')
    for p in D.glob('*/*.parquet'):
        if 'value' not in pq.read_schema(p).names:continue
        t=pd.read_parquet(p)
        save(t.groupby(['source','sheet']).agg(rows=('raw','size'),numeric=('value','count'),labels=('label','nunique'),minimum=('value','min'),maximum=('value','max')).reset_index(),p.stem+'_sheets')
    for p in D.glob('*/cybench/yield.parquet'):
        t=pd.read_parquet(p)
        t['yield']=pd.to_numeric(t['yield'],errors='coerce')
        t['country']=t.archive_member.str.split('/').str[2]
        save(t.groupby(['country','crop_name']).agg(rows=('adm_id','size'),numeric=('yield','count'),first=('harvest_year','min'),last=('harvest_year','max'),districts=('adm_id','nunique')).reset_index(),'cybench_coverage')

def report():
    inv=pd.read_csv(O/'inventory.csv')
    scores=pd.read_csv(O/'backtest.csv')
    t=pd.read_csv(O/'tula_yields.csv')
    x=pd.read_csv(O/'screening.csv')
    lines=['# Урожайность картофеля и яровой пшеницы','',
           f"В каталоге {len(inv)} файлов. Ошибок проверки файлов — {sum(inv.status=='error')}. Глубина проверки каждого файла указана в inventory.csv.",
           '','## Российские муниципалитеты','',
           'Выбраны хозяйства всех категорий верхнего муниципального уровня. Значения в ц/га разделены на 10. Условные пороги для проверки составляют 100 т/га картофеля и 12 т/га яровой пшеницы. Нули, нетипичные отметки источника, пропуски и неоднозначные ключи вынесены в review_yields.csv. В screening.csv показана первая причина исключения.',
           '','|Культура|Прошло фильтр по РФ|Тульская область|Медиана в области, т/га|',
           '|---|---:|---:|---:|']
    for crop,g in t.groupby('kultur'):
        n=x.loc[x.kultur.eq(crop)&x.reason.eq('ok'),'rows'].sum()
        lines.append(f'|{crop}|{n}|{len(g)}|{g.yield_t_ha.median():.3f}|')
    lines+=['','## Проверка на Тульской области','',
            'Для каждого года взяты 3 предыдущих календарных года. Нужны минимум 2 наблюдения по муниципалитету. Сравнение на одних и тех же строках. Районы имеют одинаковый вес. MAE — средняя абсолютная ошибка в т/га.',
            '','|Год|Культура|Проверено|MAE района|MAE области|WAPE района|','|---|---|---:|---:|---:|---:|']
    for (year,crop),g in scores[scores.area.eq('Tula')].groupby(['year','crop']):
        a=g.set_index('model')
        v=a.loc['mean']
        lines.append(f"|{year}|{crop}|{int(v.tested)}/{int(v.total)}|{v.mae:.2f}|{a.loc['regional','mae']:.2f}|{v.wape_pct:.1f}%|")
    lines+=['','## Ограничения','',
            'Прогноз относится к муниципалитету. Для оценки отдельного поля нужны его собственные наблюдения. Валовой сбор, фактическую убранную площадь и погоду после даты прогноза нельзя подставлять в модель как известные заранее.',
            f"Для 6 муниципалитетов вручную подобраны городские точки. Получено {len(pd.read_csv(O/'tula_weather_pairs.csv'))} пар с полным периодом с апреля по август. Корреляции по годам описательные. Одинаковая погода для двух культур не создаёт независимых сезонов.",
            'Объёмы удобрений сельхозорганизаций не равны дозе на конкретном поле. Поле area_warning отмечает превышение расчётной убранной площади над посевной более чем на 10% плюс 1 га. Эти строки остались в базовой проверке.',
            'CY-Bench хранится отдельно. Форматы исходных значений сохранены текстом. Для обучения числовые поля нужно преобразовать. Числа строк по файлам не складываются в число независимых примеров.']
    (O/'report.md').write_text(chr(10).join(lines),encoding='utf-8')

if __name__=='__main__':
    data=harvest()
    baseline(data)
    extras(data)
    weather(data)
    inventory()
    report()
    print('Complete',O)
