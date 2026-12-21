"""Run from the project directory. Default: all six independent experiments."""
import os
for var in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[var]="4"
import argparse, sys, json, joblib, math, importlib, platform, hashlib
from datetime import datetime
from ml_data import ROOT,DATA,CROPS,FARMS,TARGET,TULA,ID,FEATURES,GROUPS,CATS,require,validate
sys.path.insert(0,str(ROOT/".ml_lib"))
import numpy as np
import pandas as pd
import sklearn
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder,StandardScaler
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.ensemble import RandomForestRegressor,HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
from threadpoolctl import threadpool_limits

SEED=42
NUM=[c for c in FEATURES if c not in CATS]
BASE="history3"
BLEND="mean_top2"
EXTRAS={"catboost":"CatBoostRegressor","lightgbm":"LGBMRegressor","xgboost":"XGBRegressor"}


def available():
    found={}
    for name,cls in EXTRAS.items():
        try:
            mod=importlib.import_module(name)
            found[name]=getattr(mod,cls)
            print(name,mod.__version__)
        except Exception as e:
            print(f"Пропускаю {name}: {e}")
    return found


def pipeline(name,extra,quick):
    n=4 if quick else 220
    seed=dict(random_state=SEED)
    common=dict(n_estimators=n,learning_rate=.05,n_jobs=4,**seed)
    if name=="ridge":
        reg=Ridge(alpha=40)
    elif name=="forest":
        reg=RandomForestRegressor(n_estimators=5 if quick else 140,min_samples_leaf=6,max_features=.6,max_depth=17,n_jobs=4,**seed)
    elif name=="hist":
        reg=HistGradientBoostingRegressor(max_iter=n,learning_rate=.06,max_leaf_nodes=19,l2_regularization=2,early_stopping=False,**seed)
    elif name=="catboost":
        reg=extra[name](iterations=n,depth=6,learning_rate=.06,random_seed=SEED,verbose=False,allow_writing_files=False,thread_count=4)
    elif name=="lightgbm":
        reg=extra[name](num_leaves=21,verbosity=-1,**common)
    elif name=="xgboost":
        reg=extra[name](max_depth=5,tree_method="hist",objective="reg:squarederror",**common)
    else:
        raise ValueError(name)
    prep=ColumnTransformer([
        ("numeric",make_pipeline(SimpleImputer(strategy="median",add_indicator=True,keep_empty_features=True),StandardScaler()),NUM),
        ("labels",make_pipeline(SimpleImputer(strategy="constant",fill_value="unknown"),
           OneHotEncoder(handle_unknown="ignore",min_frequency=10,sparse_output=False,dtype=np.float32)),CATS)])
    return make_pipeline(prep,reg)


def model_matrix(t,columns=FEATURES):
    """Keep missing categories identical for Parquet inference and training."""
    z=t[columns].copy()
    for c in CATS:
        z[c]=z[c].astype(object).fillna("unknown")
    return z


def fit(name,t,extra,quick):
    if name==BASE:
        return (t.groupby("region_name")[TARGET].median().to_dict(),float(t[TARGET].median()))
    return pipeline(name,extra,quick).fit(model_matrix(t),t[TARGET])


def predict(models,x):
    preds=[]
    for name,model in models.items():
        if name==BASE:
            region,default=model
            p=x.yield_prior3_mean.fillna(x.yield_lag1).fillna(x.region_name.map(region)).fillna(default).to_numpy()
        else:
            p=model.predict(model_matrix(x,getattr(model,"input_columns",FEATURES)))
        require(np.isfinite(p).all(),"Некорректный прогноз")
        preds.append(np.maximum(0,p))
    return np.mean(preds,axis=0)


def scores(stage,name,q,p):
    rows=[]
    for area,mask in [("Russia",np.ones(len(q),bool)),("Tula",q.region_name.eq(TULA).to_numpy())]:
        for yr in [0,*sorted(q.year.unique())]:
            idx=mask if yr==0 else mask & (q.year.to_numpy()==yr)
            if not idx.any():continue
            y=q[TARGET].to_numpy()[idx]
            v=p[idx]
            rows.append(dict(stage=stage,model=name,area=area,year=yr or "both",n=len(y),
                  MAE=mean_absolute_error(y,v),RMSE=np.sqrt(mean_squared_error(y,v)),
                  R2=r2_score(y,v) if len(y)>1 and np.ptp(y)>0 else np.nan,
                  WAPE_pct=100*np.abs(y-v).sum()/y.sum()))
    return rows


def explain(models,train,test,folder,quick,groups=None):
    # Exact Shapley values for six groups, averaged over a fixed sample of reference rows.
    groups=GROUPS if groups is None else groups
    columns=sum(groups.values(),[])
    g=list(groups)
    n=len(g)
    x=test[test.region_name==TULA]
    if x.empty:x=test.iloc[:32]
    x=x.iloc[:3 if quick else 64].reset_index(drop=True)
    b=train.sample(min(len(train),2 if quick else 8),random_state=SEED)[columns].reset_index(drop=True)
    base=b.iloc[np.tile(np.arange(len(b)),len(x))].reset_index(drop=True)
    actual=x[columns].iloc[np.repeat(np.arange(len(x)),len(b))].reset_index(drop=True)
    samples=[]
    for mask in range(1<<n):
        z=base.copy()
        for i,k in enumerate(g):
            if mask & (1<<i):z[groups[k]]=actual[groups[k]]
        samples.append(z)
    values=predict(models,pd.concat(samples,ignore_index=True)).reshape(1<<n,len(x),len(b)).mean(axis=2)
    result=x[ID].copy()
    result["base_t_ha"]=values[0]
    for i,k in enumerate(g):
        result[k]=sum((values[m|(1<<i)]-values[m])/(n*math.comb(n-1,m.bit_count()))
                      for m in range(1<<n) if not m&(1<<i))
    result["prediction_t_ha"]=predict(models,x)
    require(np.allclose(result[g].sum(axis=1)+values[0],result.prediction_t_ha,atol=1e-4),"Ошибка суммы вкладов")
    csv(result,folder/"shap_groups.csv")
    csv(result[g].abs().mean().sort_values(ascending=False).rename_axis("group").reset_index(name="mean_abs_t_ha"),folder/"importance.csv")


def csv(df,p):
    df.to_csv(p,index=False,encoding="utf-8-sig")


def run(group,crop,parts,folder,extra,quick):
    folder.mkdir()
    tr,val,test,future=[p[(p.group==group)&(p.kultur==CROPS[crop])].copy() for p in parts]
    for d in [tr,val,test,future]:
        for c in CATS:d[c]=d[c].fillna("unknown")
    names=[BASE,"ridge","forest","hist",*extra]
    all_scores=[]
    def evaluate(stage,t,q,top=None,retain=()):
        out=q[ID+[TARGET]].copy()
        mae={}
        retained={}
        for name in names:
            print(f"  {stage} {name}",flush=True)
            model=fit(name,t,extra,quick)
            if name in retain:
                retained[name]=model
            out[name]=predict({name:model},q)
            mae[name]=mean_absolute_error(q[TARGET],out[name])
        if top is None:
            top=sorted([m for m in names if m!=BASE],key=mae.get)[:2]
        out[BLEND]=out[top].mean(axis=1)
        mae[BLEND]=mean_absolute_error(q[TARGET],out[BLEND])
        for name in mae:all_scores.extend(scores(stage,name,q,out[name].to_numpy()))
        csv(out,folder/f"{stage}_predictions.csv")
        return top,mae,out,retained
    top,errors,_,_=evaluate("validation",tr,val)
    win=min(errors,key=errors.get)
    chosen=top if win==BLEND else [win]
    print(f"  Выбор по MAE на валидации: {win} {chosen}",flush=True)
    trainval=pd.concat([tr,val],ignore_index=True)
    _,_,holdout,eval_models=evaluate("test",trainval,test,top,chosen)
    metrics=pd.DataFrame(all_scores)
    metrics["selected"]=metrics.model.eq(win)
    metrics["category"]=group
    metrics["crop"]=crop
    csv(metrics,folder/"metrics.csv")
    require(np.allclose(predict(eval_models,test),holdout[win],atol=1e-4),"Расхождение сохранённых прогнозов")
    explain(eval_models,trainval,test,folder,quick)
    del eval_models
    full=pd.concat([trainval,test],ignore_index=True)
    final={m:fit(m,full,extra,quick) for m in chosen}
    meta=dict(category=group,crop=crop,selected=win,components=chosen,features=FEATURES,trained_through=2025)
    joblib.dump(dict(**meta,models=final),folder/"model.joblib",compress=2)
    restored=joblib.load(folder/"model.joblib")
    result=future[ID+["yield_prior3_n","prior5_seasons"]].copy()
    result["predicted_t_ha"]=predict(restored["models"],future)
    require(np.allclose(result.predicted_t_ha,predict(final,future)),"Ошибка сохранения")
    result["category"]=group
    csv(result,folder/"forecast_2026.csv")
    (folder/"selection.json").write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding="utf8")
    return metrics,result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--group",choices=[*FARMS,"each"],default="each")
    parser.add_argument("--crop",choices=[*CROPS,"both"],default="both")
    parser.add_argument("--smoke",action="store_true",help="Синтетическая проверка без обучения на данных проекта")
    parser.add_argument("--core",action="store_true",help="Только scikit-learn и базовый прогноз")
    parser.add_argument("--require-extras",action="store_true")
    parser.add_argument("--check",action="store_true",help="Проверка данных без обучения")
    args=parser.parse_args()
    extra={} if args.core else available()
    if args.require_extras:require(len(extra)==3,"Установи дополнительные библиотеки")
    sources=[DATA/(k+".parquet") for k in ["train","validation","test","forecast"]]
    if args.smoke:
        import tempfile
        tmp=tempfile.TemporaryDirectory()
        path=__import__("pathlib").Path(tmp.name)
        parts=synthetic()
        pairs=[("all","potato")]
    else:
        parts=[pd.read_parquet(p) for p in sources]
        for df,(lo,hi) in zip(parts,[(2007,2021),(2022,2023),(2024,2025),(2026,2026)]):
            require(df.year.between(lo,hi).all() and df.year.min()==lo and df.year.max()==hi,"Неверные годы в файлах")
        validate(pd.concat(parts,ignore_index=True))
        if args.check:
            for name,part in zip(sources,parts):
                print(name.name,len(part),part.year.min(),part.year.max())
                require(len(part.groupby(["group","kultur"]))==6,"Не хватает групп")
            print("Проверка пройдена. Обучение не запускалось.")
            return
        path=ROOT/"runs"/datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path.mkdir(parents=True)
        pairs=[(g,c) for g in FARMS for c in CROPS if args.group in ("each",g) and args.crop in ("both",c)]
        meta=dict(python=platform.python_version(),sklearn=sklearn.__version__,pandas=pd.__version__,numpy=np.__version__,
                  extras={n:sys.modules[n].__version__ for n in extra},seed=SEED,arguments=vars(args),
                  inputs={s.name:hashlib.sha256(s.read_bytes()).hexdigest() for s in sources})
        (path/"run.json").write_text(json.dumps(meta,indent=2),encoding="utf8")
        print("Папка результатов",path)
    stats=[]; forecasts=[]
    with threadpool_limits(limits=4):
        for i,(g,c) in enumerate(pairs,1):
            print(f"[{i}/{len(pairs)}] {FARMS[g]} / {CROPS[c]}",flush=True)
            metrics,pred=run(g,c,parts,path/f"{g}_{c}",extra,args.smoke)
            stats.append(metrics);forecasts.append(pred)
            a=pd.concat(stats,ignore_index=True)
            csv(a,path/"metrics.csv")
            summary=a[(a.year=="both")&(a.stage=="test")&a.selected]
            csv(summary,path/"summary.csv")
            y=pd.concat(forecasts,ignore_index=True)
            csv(y[y.region_name.eq(TULA)],path/"tula_2026.csv")
    if args.smoke:
        tmp.cleanup()
        print("Проверка на синтетических данных пройдена")
    else:
        print(summary.to_string(index=False))
        print("Готово",path)


def synthetic():
    rng=np.random.default_rng(SEED)
    t=pd.DataFrame(rng.normal(size=(280,len(NUM))),columns=NUM)
    t["year"]=np.repeat(range(2020,2027),40)
    t["group"]="all";t["kultur"]=CROPS["potato"]
    t["oktmo"]=t["oktmo_stable"]=t["municipality"]=(t.index%40).astype(str)
    t["region_name"]=np.where(t.index%2,TULA,"B")
    t["soil_type"]=np.where(t.year>2023,"unknown","X")
    t["soil_zone"]="Z"
    t.loc[t.index%7==0,"ref_humus"]=np.nan
    t[TARGET]=np.where(t.year==2026,np.nan,15+t.geo_lat*2+rng.normal(size=len(t)))
    return [t[t.year.between(a,b)] for a,b in [(2020,2021),(2022,2023),(2024,2025),(2026,2026)]]


if __name__=="__main__":
    main()
