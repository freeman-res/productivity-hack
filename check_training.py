"""Перепроверка собственных локальных запусков. Не загружайте чужие joblib-файлы."""
import argparse
import json
import train
import joblib
import numpy as np
import pandas as pd

from ml_data import ROOT, ID, TARGET, TULA, GROUPS, CROPS, FARMS, require
from train_more import load_parts, STACK, BASE, FOLDS


def read(path):
    # XGBoost exports shortest round-trip float32 decimals. Recover the actual
    # values used by the scorer before comparing with the other float64 columns.
    t=pd.read_csv(path, dtype={"oktmo_stable":str, "oktmo":str,"year":str})
    if "xgboost" in t:
        t["xgboost"]=t["xgboost"].astype(np.float32).astype(float)
    return t


def same(left, right, label, atol=1e-8):
    a,b=np.asarray(left, float),np.asarray(right, float)
    require(a.shape==b.shape and np.allclose(a,b,rtol=1e-8,atol=atol,equal_nan=True),label)


def aligned(q, saved):
    for k in ID:
        require(q[k].astype(str).tolist()==saved[k].astype(str).tolist(),f"Порядок строк или значение {k}")
    if TARGET in q and TARGET in saved:
        same(q[TARGET],saved[TARGET],"Фактические значения изменились")


def metrics_from_predictions(q,saved,stage,names,metrics):
    forecasts=saved[names].to_numpy(dtype=float)
    require(np.isfinite(forecasts).all() and (forecasts>=0).all(),"Некорректный прогноз")
    for area in ("Russia","Tula"):
        scope=np.ones(len(q),dtype=bool) if area=="Russia" else q.region_name.eq(TULA).to_numpy()
        for year in ["both",*map(str,sorted(q.year.unique()))]:
            mask=scope if year=="both" else scope & (q.year.to_numpy()==int(year))
            if not mask.any():
                continue
            y=q[TARGET].to_numpy()[mask,None]
            err=forecasts[mask]-y
            ss=((y-y.mean())**2).sum()
            expected=np.column_stack([np.full(len(names),len(y)), np.abs(err).mean(axis=0),
                np.sqrt((err**2).mean(axis=0)),1-(err**2).sum(axis=0)/ss if ss else np.full(len(names),np.nan),
                100*np.abs(err).sum(axis=0)/np.abs(y).sum()])
            rows=metrics[(metrics.area==area)&(metrics.year==year)&(metrics.stage==stage)].set_index("model")
            require(len(rows)==len(names),"Количество строк с метриками")
            same(expected,rows.loc[names,["n","MAE","RMSE","R2","WAPE_pct"]],f"Метрики {stage} {area} {year}")


def check_run(path, parts, hashes):
    info=json.loads((path/"run.json").read_text(encoding="utf-8"))
    require(info["inputs"]==hashes,"Изменились файлы выборок")
    args=info["arguments"]
    pairs=[(g,c) for g in FARMS for c in CROPS if args["group"] in ("each",g) and args["crop"] in ("both",c)]
    reports=[]; forecasts=[]
    for group,crop in pairs:
        folder=path/f"{group}_{crop}"
        tr,val,test,future=[d[(d.group==group)&(d.kultur==CROPS[crop])].reset_index(drop=True) for d in parts]
        metrics=read(folder/"metrics.csv")
        spec=json.loads((folder/"selection.json").read_text(encoding="utf-8"))
        pv=read(folder/"validation_predictions.csv")
        pt=read(folder/"test_predictions.csv")
        names=[k for k in pv.columns if k not in ID+[TARGET]]
        require(list(pv.columns)==list(pt.columns),"Различающиеся наборы кандидатов")
        require(set(metrics.category)=={group} and set(metrics.crop)=={crop},"Группа отчёта")
        aligned(val,pv)
        aligned(test,pt)
        err=pv[names].sub(pv[TARGET],axis=0).abs().mean()
        winner=err.idxmin()
        require(winner==spec["selected"] and (metrics.selected==metrics.model.eq(winner)).all(),"Выбор по валидации")
        if STACK in names:
            oof=read(folder/"oof.csv")
            source=tr[tr.year.between(FOLDS[0][0],FOLDS[-1][-1])]
            aligned(source,oof)
            for start,end in FOLDS:
                fit_years=oof.loc[oof.year.astype(int).between(start,end),"trained_through"]
                require(len(fit_years)>0 and (fit_years==start-1).all(),"Нарушена хронология OOF")
            weights=spec["stack_weights"]
            require(min(weights.values())>=0 and set(weights)==set(names)-{STACK},"Неверный состав смеси")
            same(sum(weights.values()),1,"Веса не нормированы")
            for t in (pv,pt):
                same(t[STACK],sum(t[k]*v for k,v in weights.items()),"Неверные веса стекинга")
        else:
            top=[k for k in err.sort_values(kind="stable").index if k not in (BASE,train.BLEND)][:2]
            for t in (pv,pt):
                same(t[train.BLEND],t[top].mean(axis=1),"Состав ансамбля")
        for stage,q,table,fit_rows in [("validation",val,pv,tr),("test",test,pt,pd.concat([tr,val]))]:
            metrics_from_predictions(q,table,stage,names,metrics)
            # Независимый расчёт базового варианта.
            history=q[["yield_lag1","yield_lag2","yield_lag3"]]
            ref=history.mean(axis=1).where(history.count(axis=1)>=2,q.yield_lag1)
            ref=ref.fillna(q.region_name.map(fit_rows.groupby("region_name")[TARGET].median())).fillna(fit_rows[TARGET].median())
            same(ref,table[BASE],"Базовая линия")
        shap=read(folder/"shap_groups.csv")
        local=pt[pt.region_name.eq(TULA)]
        local=local.head(64) if len(local) else pt.head(32)
        if spec.get("quick",False):
            local=local.head(3)
        aligned(local,shap)
        same(shap.prediction_t_ha,local[winner],"Прогноз объяснений",1e-4)
        same(shap.base_t_ha+shap[list(GROUPS)].sum(axis=1),shap.prediction_t_ha,"Сумма вкладов",1e-4)
        saved=read(folder/"forecast_2026.csv")
        aligned(future,saved)
        item=joblib.load(folder/"model.joblib")
        require(item["trained_through"]==2025 and item["selected"]==winner,"Метаданные модели")
        pred=train.predict(item["models"],future)
        same(pred,saved.predicted_t_ha,"Прогноз после загрузки модели",1e-5)
        forecasts.append(saved[saved.region_name.eq(TULA)])
        reports.append(metrics)
        print(f"OK {folder.name} / {winner} / test {len(test)} / 2026 {len(future)}",flush=True)
    total=pd.concat(reports,ignore_index=True)
    summary=total[(total.year=="both")&(total.stage=="test")&total.selected].reset_index(drop=True)
    pd.testing.assert_frame_equal(total,read(path/"metrics.csv"))
    pd.testing.assert_frame_equal(summary,read(path/"summary.csv"))
    pd.testing.assert_frame_equal(pd.concat(forecasts,ignore_index=True),read(path/"tula_2026.csv"))
    print(f"OK {path.name}: {len(total)} строк метрик, {len(summary)} строк сводки")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--more",action="store_true")
    parser.add_argument("--run",help="Имя папки запуска")
    args=parser.parse_args()
    base=ROOT/("runs_more" if args.more else "runs")
    dirs=sorted(p.parent for p in base.glob("*/run.json"))
    require(bool(dirs),"Запусков пока нет")
    path=base/args.run if args.run else dirs[-1]
    require(path in dirs and path.resolve().parent==base.resolve(),"Укажите папку собственного запуска")
    check_run(path,*load_parts())
