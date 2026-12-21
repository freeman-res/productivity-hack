"""Вторая серия экспериментов. Не перезаписывает runs и prepared."""
import argparse
import hashlib
import json
import platform
import tempfile
from datetime import datetime
from pathlib import Path
import train as original
import joblib
import numpy as np
import pandas as pd
import sklearn
from threadpoolctl import threadpool_limits

from ml_data import ROOT,DATA,CROPS,FARMS,TARGET,TULA,ID,FEATURES,GROUPS,require,validate
from yield_models import BASE,STACK,KEY,INPUTS,YieldEnsemble,fit_one,infer,learn_weights

FILES = ["train","validation","test","forecast"]
INTERVALS = [(2007,2021),(2022,2023),(2024,2025),(2026,2026)]
FOLDS = [(2016,2017),(2018,2019),(2020,2021)]
OUTPUT = ROOT / "runs_more"


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False),encoding="utf-8")


def load_parts():
    parts, hashes = [], {}
    for fname,(lo,hi) in zip(FILES,INTERVALS):
        path=DATA/(fname+".parquet")
        hashes[path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
        t=pd.read_parquet(path)
        require(set(t.year.unique())==set(range(lo,hi+1)), f"Ошибка разбиения {fname}")
        require(set(t.groupby(["group","kultur"]).groups)==
                {(g,c) for g in FARMS for c in CROPS.values()}, f"Неполные группы {fname}")
        parts.append(t)
    all_rows=pd.concat(parts,ignore_index=True)
    validate(all_rows)
    lags=all_rows[["yield_lag1","yield_lag2","yield_lag3"]]
    require((lags.count(axis=1)==all_rows.yield_prior3_n).all(),"Неверный счётчик наблюдений")
    avg=lags.mean(axis=1).where(lags.count(axis=1)>=2)
    require(np.allclose(avg,all_rows.yield_prior3_mean,equal_nan=True),"Ошибка исторического среднего")
    return parts,hashes


def fit_block(tr,q,names,cat,quick,stage):
    require(tr.year.max()<q.year.min(), "Пересечение годов обучения и оценки")
    preds={}
    models={}
    for name in names:
        print(f"  {stage} / {name}",flush=True)
        model=fit_one(name,tr,cat,quick)
        preds[name]=infer(name,model,q)
        if stage=="test":
            models[name]=model
    return pd.DataFrame(preds,index=q.index), models


def stack_weights(tr,names,cat,quick,folder):
    # Все прогнозы для весов сделаны на годах, следующих за обучением.
    require(tr.year.max()<=2021,"В калибровку попали данные после 2021 года")
    oof=[]
    for lo,hi in FOLDS:
        a=tr[tr.year<lo]
        b=tr[tr.year.between(lo,hi)]
        require(len(a)>0 and set(b.year)==set(range(lo,hi+1)),"Нет данных для временного блока")
        p,_=fit_block(a,b,names,cat,quick,f"OOF {lo}–{hi}")
        p=p.join(b[ID+[TARGET]])
        p["trained_through"]=int(a.year.max())
        oof.append(p)
    cal=pd.concat(oof,ignore_index=True)
    require(not cal.duplicated([KEY,"year"]).any(),"Повторяющиеся строки OOF")
    weights=learn_weights(cal[names],cal[TARGET])
    original.csv(cal,folder/"oof.csv")
    write_json(folder/"weights.json",weights)
    return weights


def bundle(fitted,winner,weights):
    if winner==BASE:
        return {BASE:fitted[BASE]}
    use=weights if winner==STACK else {winner:1.}
    use={name:w for name,w in use.items() if w>0}
    return {winner:YieldEnsemble({m:fitted[m] for m in use},use)}


def run_one(parts,g,c,folder,cat,quick=False):
    tr,val,test,future=[t[(t.group==g)&(t.kultur==CROPS[c])].reset_index(drop=True) for t in parts]
    folder.mkdir()
    names=[BASE,"extra_trees","residual","district"]
    if cat is not None:
        names.append("cat_native")
    weights=stack_weights(tr,names,cat,quick,folder)
    metrics=[]
    def evaluate(stage,t,q):
        p,models=fit_block(t,q,names,cat,quick,stage)
        p[STACK]=sum(weights[m]*p[m] for m in names)
        for name in p:
            metrics.extend(original.scores(stage,name,q,p[name].to_numpy()))
        original.csv(pd.concat([q[ID+[TARGET]],p],axis=1),folder/f"{stage}_predictions.csv")
        return p,models

    pv,_=evaluate("validation",tr,val)
    errors=pv.sub(val[TARGET],axis=0).abs().mean()
    winner=errors.idxmin()
    chosen=[n for n in names if weights[n]>0] if winner==STACK else [winner]
    print(f"  Выбор по MAE валидации: {winner}",flush=True)
    meta=dict(category=g,crop=c,selected=winner,components=chosen,
              features=FEATURES if winner==BASE else INPUTS,
              trained_through=2025,validation_mae=errors.to_dict(),stack_weights=weights,quick=quick)
    write_json(folder/"selection.json",meta)
    trainval=pd.concat([tr,val],ignore_index=True)
    pt,fitted=evaluate("test",trainval,test)
    reports=pd.DataFrame(metrics)
    reports["selected"]=reports.model.eq(winner)
    reports["category"]=g
    reports["crop"]=c
    original.csv(reports,folder/"metrics.csv")
    selected=bundle(fitted,winner,weights)
    require(np.allclose(original.predict(selected,test),pt[winner]),"Ошибка сборки ансамбля")
    grouped={**GROUPS,"location":[*GROUPS["location"],KEY]}
    original.explain(selected,trainval,test,folder,quick,groups=grouped)
    del selected,fitted
    full=pd.concat([trainval,test],ignore_index=True)
    final=bundle({m:fit_one(m,full,cat,quick) for m in chosen},winner,weights)
    model_path=folder/"model.joblib"
    joblib.dump(dict(**meta,models=final),model_path,compress=2)
    restored=joblib.load(model_path)
    pred=future[ID+["yield_prior3_n","prior5_seasons"]].copy()
    pred["predicted_t_ha"]=original.predict(restored["models"],future)
    require(np.allclose(pred.predicted_t_ha,original.predict(final,future)),"Ошибка сохранения")
    pred["category"]=g
    original.csv(pred,folder/"forecast_2026.csv")
    return reports,pred


def synthetic():
    # Только искусственные данные, включая район без истории и неизвестный тип почвы.
    rng=np.random.default_rng(original.SEED)
    parts=[]
    ids=np.arange(48)
    yields=[]
    for y in range(2007,2027):
        x=pd.DataFrame(rng.normal(size=(len(ids),len(original.NUM))),columns=original.NUM)
        x["year"]=y
        x["group"]="all"
        x["kultur"]=CROPS["potato"]
        x[KEY]=x["oktmo"]=x["municipality"]=(ids+10000000).astype(str)
        x["region_name"]=np.where(ids%2,"B",TULA)
        x["soil_type"]=np.where(y>=2022,"new","old")
        x["soil_zone"]="Z"
        x.loc[ids%3==0,"ref_ph_water"]=np.nan
        for j in [1,2,3]:
            x[f"yield_lag{j}"]=yields[-j] if len(yields)>=j else np.nan
        lags=x[["yield_lag1","yield_lag2","yield_lag3"]]
        x["yield_prior3_n"]=lags.count(axis=1)
        x["yield_prior3_mean"]=lags.mean(axis=1).where(x.yield_prior3_n>=2)
        x[TARGET]=np.nan if y==2026 else 13+ids%6+.1*(y-2007)+x.geo_lon+rng.normal(size=len(ids))
        if y<2024:
            x.loc[ids==47,TARGET]=np.nan
        yields.append(x[TARGET].to_numpy())
        parts.append(x[x[TARGET].notna()] if y<2026 else x)
    t=pd.concat(parts,ignore_index=True)
    return [t[t.year.between(a,b)].copy() for a,b in INTERVALS]


def comparison(path,summary,hashes):
    # Сопоставление только после выбора моделей, только с идентичными исходными файлами.
    cols=["category","crop","area","n"]
    for previous in sorted((ROOT/"runs").glob("*/summary.csv"),reverse=True):
        info=json.loads((previous.parent/"run.json").read_text(encoding="utf8"))
        if info["inputs"]!=hashes:
            continue
        old=pd.read_csv(previous)
        joined=summary.merge(old[cols+["model","MAE","WAPE_pct"]],on=cols,
                             suffixes=("_new","_old"),validate="1:1")
        if len(joined)!=len(summary):
            continue
        for suffix,source in (("old",previous.parent),("new",path)):
            report=pd.read_csv(source/"metrics.csv")
            valid=report[(report.stage=="validation")&(report.area=="Russia")
                         &(report.year=="both")&report.selected]
            joined=joined.merge(valid[["category","crop","MAE"]].rename(
                columns={"MAE":f"validation_mae_{suffix}"}),on=["category","crop"],validate="m:1")
        joined["prefer_by_validation"]=np.where(
            joined.validation_mae_new<joined.validation_mae_old,"new","old")
        joined["delta_mae_new_minus_old"]=joined.MAE_new-joined.MAE_old
        joined["reference"]=previous.parent.name
        original.csv(joined,path/"comparison.csv")
        return


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--group",choices=[*FARMS,"each"],default="each")
    parser.add_argument("--crop",choices=[*CROPS,"both"],default="both")
    parser.add_argument("--core",action="store_true",help="Без CatBoost")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--smoke",action="store_true")
    mode.add_argument("--check",action="store_true")
    args=parser.parse_args()
    cat=None
    if not args.core:
        import catboost
        cat=catboost.CatBoostRegressor
        print("CatBoost",catboost.__version__)
    if args.smoke:
        with tempfile.TemporaryDirectory() as tmp,threadpool_limits(limits=2):
            run_one(synthetic(),"all","potato",Path(tmp)/"demo",cat,True)
        print("Синтетическая проверка пройдена")
        return
    parts,hashes=load_parts()
    if args.check:
        print("Данные проверены",list(map(len,parts)))
        return
    pairs=[(g,c) for g in FARMS for c in CROPS if args.group in ("each",g) and args.crop in ("both",c)]
    path=OUTPUT/datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path.mkdir(parents=True)
    write_json(path/"run.json",dict(inputs=hashes,arguments=vars(args),python=platform.python_version(),
               sklearn=sklearn.__version__,pandas=pd.__version__,numpy=np.__version__,seed=original.SEED,
               catboost=catboost.__version__ if cat else None,folds=FOLDS))
    print("Папка результатов",path,flush=True)
    results=[]; forecasts=[]
    with threadpool_limits(limits=4):
        for i,(g,c) in enumerate(pairs,1):
            print(f"[{i}/{len(pairs)}] {FARMS[g]} / {CROPS[c]}",flush=True)
            metrics,pred=run_one(parts,g,c,path/f"{g}_{c}",cat)
            results.append(metrics)
            forecasts.append(pred)
            a=pd.concat(results,ignore_index=True)
            original.csv(a,path/"metrics.csv")
            summary=a[(a.year=="both")&(a.stage=="test")&a.selected]
            original.csv(summary,path/"summary.csv")
            y=pd.concat(forecasts,ignore_index=True)
            original.csv(y[y.region_name.eq(TULA)],path/"tula_2026.csv")
    comparison(path,summary,hashes)
    print(summary.to_string(index=False))
    print("Готово",path)


if __name__=="__main__":
    main()
