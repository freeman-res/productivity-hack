import type { PlanForm } from "./PlanPage";
import { useState } from "react";
import { categoryLabels, type Category, type DataBundle } from "../data/types";
import { evaluate, seasons, solve, stress, thresholds, type Farm, type Plan, type Shock } from "../utils/planner";
import { formatNumber as num, formatSigned } from "../utils/formatters";
import "./DecisionCenter.css";

const example = {area:"1000",budget:"100000000",loss:"50000000",pPrice:"12000",wPrice:"18000",pCost:"250000",wCost:"40000"};
const calm:Shock = {yieldDrop:0,priceDrop:0,costRise:0,budgetDrop:0,year:0};
const titles = ["Осторожная","Сбалансированная","Доходная"];
const crops = ["Картофель","Яровая пшеница"];
const panels = ["Агростратег","Стресс-тест","Обратный расчёт"];
const shocks = [
  ["yieldDrop","Урожайность",30],["priceDrop","Цена продажи",25],
  ["costRise","Затраты",20],["budgetDrop","Бюджет",20],
] as const;
const money = (x:number) => num(x,2)+" ₽";
const parse = (s:string) => {
  const clean=s.replace(/\s/g,"").replace(",",".");
  return /^\d+(\.\d{1,2})?$/.test(clean) ? Number(clean) : NaN;
};

function Mix({plan}:{plan:Plan}) {
  return <>
    <span className="dc-bar"><i style={{width:100*plan.potato/(plan.potato+plan.wheat)+"%"}} /></span>
    <span className="dc-between"><span>Картофель</span><b>{num(plan.potato)} га</b></span>
    <span className="dc-between"><span>Пшеница</span><b>{num(plan.wheat)} га</b></span>
  </>;
}

function Summary({farm,plan}:{farm:Farm;plan:Plan}) {
  const max = Math.max(1,...plan.past.map(p=>Math.abs(p.profit)));
  return <>
    <div className="dc-table"><table>
      <thead><tr><th>Культура</th><th>т/га</th><th>Сбор, т</th><th>Затраты, ₽</th><th>Выручка, ₽</th></tr></thead>
      <tbody>{crops.map((c,i)=><tr key={c}><th>{c}</th><td>{num(farm.season.yields[i])}</td><td>{num(plan.tons[i])}</td>
        <td>{num(farm.cost[i]*(i===0?plan.potato:plan.wheat))}</td><td>{num(plan.tons[i]*farm.price[i])}</td></tr>)}</tbody>
    </table></div>
    <div className="dc-totals"><div>Выручка<b>{money(plan.revenue)}</b></div><div>Затраты<b>{money(plan.cost)}</b></div><div>Свободный бюджет<b>{money(farm.budget-plan.cost)}</b></div></div>
    <h3>Если повторится урожай прошлых лет</h3>
    <p>Прибыль в млн ₽ при выбранных ценах и затратах. Убыточных сезонов — {plan.past.filter(p=>p.profit<0).length} из {plan.past.length}.</p>
    <div className="dc-chart">{plan.past.map(p=><div key={p.year} title={money(p.profit)}>
      <b>{num(p.profit/1e6,1)}</b><span><i className={p.profit<0?"negative":""} style={{height:Math.abs(p.profit)/max*46+"px"}} /></span><small>{p.year}</small>
    </div>)}</div>
    <p>Цены и затраты одинаковы для всех сезонов. Худший исход среди проверенных вариантов не ограничивает будущие убытки.</p>
  </>;
}

function Goal({farm,plan,goal,setGoal}:{farm:Farm;plan:Plan;goal:string;setGoal:(v:string)=>void}) {
  const target=parse(goal);
  const valid=Number.isFinite(target) && target<=1e14;
  const result=valid ? solve(farm,target) : null;
  const best=result?.plans?.[2];
  return <>
    <label>Целевая прибыль, ₽<input inputMode="decimal" value={goal} onChange={e=>setGoal(e.target.value)}/></label>
    {!valid && <p role="alert">Введите неотрицательную сумму до 100 трлн ₽ с точностью до копейки.</p>}
    {best && <>
      {result?.goal ? <div className="dc-insight"><strong>Цель достижима</strong>
        Минимальные затраты — {money(result.goal.cost)}. Картофель займёт {num(result.goal.potato)} га, пшеница — {num(result.goal.wheat)} га. Расчётная прибыль составит {money(result.goal.profit)}.</div> :
        <div className="dc-warning"><strong>Цель недостижима при заданных условиях</strong>
        Максимальная прибыль — {money(best.profit)}. До цели не хватает {money(target-best.profit)}.</div>}
      <h3>Если оставить выбранные площади</h3>
      <p>В каждой строке меняется только цена или только урожайность одной культуры. Порог округлён вверх. Прочие параметры остаются прежними.</p>
      <div className="dc-table"><table><thead><tr><th>Культура</th><th>Цена от, ₽/т</th><th>Урожайность от, т/га</th></tr></thead>
        <tbody>{([0,1] as const).map(i=>{
          const t=thresholds(farm,plan,target,i);
          const ceil=(n:number|null)=>n===null?"—":num(Math.ceil(n*100)/100);
          return <tr key={i}><th>{crops[i]}</th><td>{ceil(t.price)}</td><td>{ceil(t.yield)}</td></tr>;
        })}</tbody></table></div>
      <p>Тире означает, что при нулевой площади, сборе или цене этот параметр нельзя использовать для расчёта.</p>
    </>}
  </>;
}

export default function DecisionCenter({data,id,category,onPlace,onCategory,onPlan}:{
  onPlan:(form:PlanForm)=>void;
  data:DataBundle; id:string|null; category:Category; onPlace:(id:string)=>void; onCategory:(c:Category)=>void;
}) {
  const [values,setValues]=useState(example);
  const [choice,setChoice]=useState(1);
  const [panel,setPanel]=useState(0);
  const [shock,setShock]=useState(calm);
  const [applied,setApplied]=useState(false);
  const [goal,setGoal]=useState("30000000");
  const place=data.places.find(p=>p.id===id) ?? data.places.find(p=>p.id==="70504000" && category==="all") ??
    data.places.find(p=>{
      const local=seasons(data,p.id,category);
      return local.season && local.history.length;
    }) ?? data.places[0];
  const {season,history}=seasons(data,place?.id,category);
  const read=(key:keyof typeof example)=>parse(values[key]);
  const invalid=(key:keyof typeof example)=>{
    if(key==="loss"&&!values.loss.trim()) return false;
    const max=key==="area"?1e7:key==="budget"||key==="loss"?1e14:1e9;
    return !(read(key)>=0 && read(key)<=max) || (key==="area" && !read(key));
  };
  const bad=(Object.keys(values) as (keyof typeof example)[]).some(invalid);
  const base:Farm|null=season && !bad && history.length ? {
    season,history,area:read("area"),budget:read("budget"),loss:values.loss.trim()?read("loss"):null,
    price:[read("pPrice"),read("wPrice")],cost:[read("pCost"),read("wCost")],
  }:null;
  const selectedShock = shock.year && !history.some(h=>h.year===shock.year) ? {...shock,year:0} : shock;
  const adjusted=base && stress(base,selectedShock);
  const farm=applied?adjusted:base;
  const result=farm && solve(farm);
  const plans=result?.plans;
  const plan=plans?.[choice];
  const original=base && solve(base).plans?.[choice];
  const preview=adjusted && original && evaluate(adjusted,original.potato);
  const changed=Object.values(selectedShock).some(Boolean);
  function resetStress(){setApplied(false);setShock(calm)}
  function reset(){resetStress();setValues(example);setGoal("30000000");setChoice(1);setPanel(0)}
  function field(key:keyof typeof example,label:string) {
    return <label>{label}<input inputMode="decimal" aria-invalid={invalid(key)} placeholder={key==="loss"?"Без лимита":""}
      value={values[key]} onChange={e=>{setApplied(false);setValues({...values,[key]:e.target.value})}}/></label>;
  }
  return <div className="dc">
    <div className="page-heading"><div><h1>Центр принятия решений</h1>
      <p>Посевная {data.manifest.forecast_year} · {data.manifest.region} · {place?.name}</p></div>
      <button className="button secondary" disabled={!plan} onClick={()=>window.print()}>Печать / PDF</button></div>
    {base && <div className="dc-print">
      <strong>{categoryLabels[category]} · {titles[choice]} стратегия</strong>
      <p>Площадь {num(base.area)} га · Бюджет {money(base.budget)} · Лимит убытка {base.loss===null?"не задан":money(base.loss)}</p>
      {crops.map((c,i)=><p key={c}>{c} · {num(base.season.yields[i])} т/га · {num(base.price[i])} ₽/т · {num(base.cost[i])} ₽/га</p>)}
      <p>Финансовые параметры задаёт пользователь. Начальные значения служат примером.</p>
    </div>}
    <div className="dc-layout">
      <aside className="card">
        <div className="dc-between"><h2>Хозяйство</h2><button className="dc-link" onClick={reset}>Сбросить</button></div>
        <label>Муниципалитет<select value={place?.id} onChange={e=>{resetStress();onPlace(e.target.value)}}>
          {data.places.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
        <label>Категория хозяйств<select value={category} onChange={e=>{resetStress();onCategory(e.target.value as Category)}}>
          {Object.entries(categoryLabels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
        <div className="dc-two">{field("area","Площадь, га")}{field("budget","Бюджет, ₽")}</div>
        {field("loss","Допустимый убыток за сезон, ₽")}
        <p>Оставьте поле пустым для расчёта без ограничения потерь.</p>
        {crops.map((crop,i)=><div className="dc-crop" key={crop}><div className="dc-between"><b>{crop}</b><span>{num(season?.yields[i])} т/га</span></div>
          <div className="dc-two">{field(i?"wPrice":"pPrice","Цена, ₽/т")}{field(i?"wCost":"pCost","Затраты, ₽/га")}</div></div>)}
        <p>Исходные суммы и площадь заданы для примера. Введите свои значения. Прогноз относится к муниципалитету.</p>
        {bad && <div role="alert" className="dc-warning">Проверьте выделенные поля. Площадь от 0,01 до 10 млн га, цена и затраты до 1 млрд, суммы до 100 трлн ₽. До двух знаков после запятой.</div>}
      </aside>
      <div className="dc-main">
        <div className="dc-tabs">{panels.map((title,i)=><button key={title} aria-pressed={i===panel} onClick={()=>setPanel(i)}>{title}</button>)}</div>
        {!season ? <p className="dc-warning" role="alert">Для расчёта нужны прогнозы по двум культурам. Как минимум один из них отсутствует. Выберите другой муниципалитет или категорию.</p> :
          !history.length ? <p className="dc-warning">Для оценки риска нет общих сезонов двух культур. Измените категорию или район.</p> :
          bad ? <p className="dc-warning">Исправьте параметры хозяйства для продолжения.</p> : null}
        {farm && <div className="dc-between dc-state"><span>{applied?"Стресс-сценарий":"Базовый прогноз"} · {farm.season.year} · {num(farm.area)} га</span>
          {changed && <button className="dc-link" onClick={resetStress}>Сбросить стресс-тест</button>}</div>}
        {applied && farm && <div className="dc-scenario">
          Бюджет {money(farm.budget)} · Урожайность −{shock.yieldDrop}% · Цены −{shock.priceDrop}% · Затраты +{shock.costRise}% · Бюджет −{shock.budgetDrop}%
          <br/>{crops.map((name,i)=>name+" "+num(farm.season.yields[i])+" т/га").join(" · ")}
        </div>}
        {result?.error && <div role="alert" className="dc-warning">{result.error==="budget" ?
          <>Бюджета недостаточно для всей площади. Минимум — {money(result.minimum!)}. Не хватает {money(result.minimum!-farm!.budget)}.</> :
          "Ни один план в пределах бюджета не укладывается в лимит убытка. Измените площадь, бюджет или допустимый убыток."}</div>}
        {plans && plan && farm && <>
          <div className="dc-cards">{plans.map((p,i)=><button key={i} aria-pressed={i===choice} onClick={()=>setChoice(i)}>
            <span className="dc-between"><b>{titles[i]}</b><span className="dc-radio" /></span>
            <strong>{num(p.profit/1e6,2)} <small>млн ₽</small></strong>
            <small>Расчётная прибыль</small>
            <Mix plan={p}/>
            <span className="dc-worst">Худший исход · {p.worst.year}<b>{money(p.worst.profit)}</b></span>
          </button>)}</div>
          <p className="dc-note">{plans[0].potato===plans[2].potato ? "При этих условиях все стратегии совпадают. " : ""}
            Вся площадь распределяется с шагом 0,01 га. Лимит убытка проверяется для расчётного сезона и каждого общего года истории.</p>
          <section className="card dc-panel" hidden={panel!==0}>
            <h2>{titles[choice]} стратегия</h2>
            <p>{["Максимизирует прибыль в худшем из проверенных сезонов.","Делит площадь поровну между распределениями осторожной и доходной стратегий.","Максимизирует прибыль расчётного сезона в пределах бюджета и лимита потерь."][choice]}</p>
            <Summary farm={farm} plan={plan}/>
            {applied ? <p>Для переноса в план хозяйства сбросьте стресс-тест. План использует исходный прогноз.</p> :
              <button className="button" onClick={()=>onPlan({
                district:place.id, category, total:String(farm.area), fixed:"0",
                crops:{
                  potato:{area:String(plan.potato),price:String(farm.price[0]),cost:String(farm.cost[0])},
                  wheat:{area:String(plan.wheat),price:String(farm.price[1]),cost:String(farm.cost[1])},
                },
              })}>Перенести в план хозяйства</button>}
          </section>
        </>}
        {adjusted && base && <section className="card dc-panel" hidden={panel!==1}>
          <div className="dc-between"><h2>Стресс-тест</h2><button className="dc-link" onClick={resetStress}>Сбросить условия</button></div>
          <div className="dc-controls">
          <p>Задайте изменения по отдельности или вместе. Изменения действуют на обе культуры. При выборе прошлого года берётся фактическая урожайность этого сезона.</p>
          <div className="dc-shocks">{shocks.map(([key,label,preset])=>{
            const sign=key==="costRise"?"+":"−";
            return <div key={key}><button aria-pressed={shock[key]===preset} onClick={()=>{setApplied(false);setShock({...shock,[key]:shock[key]===preset?0:preset})}}>{label} {sign}{preset}%</button>
              <div><input aria-label={label} type="range" min="0" max="100" value={shock[key]} onChange={e=>{setApplied(false);setShock({...shock,[key]:+e.target.value})}}/>
                <b>{shock[key]?sign:""}{shock[key]}%</b></div></div>;
          })}</div>
          <label>Сезон для моделирования<select value={selectedShock.year} onChange={e=>{setApplied(false);setShock({...shock,year:+e.target.value})}}>
            <option value="0">Прогноз {base.season.year}</option>{history.map(h=><option key={h.year} value={h.year}>Повторить {h.year} год</option>)}</select></label>
          </div>
          {!applied && <p className="dc-print">Условия проверки · сезон {adjusted.season.year}, урожайность −{shock.yieldDrop}%, цена −{shock.priceDrop}%, затраты +{shock.costRise}%, бюджет −{shock.budgetDrop}%.</p>}
          {preview && original && <>
            <div className="dc-totals"><div>Прибыль до<b>{money(original.profit)}</b></div><div>На тех же площадях<b>{money(preview.profit)}</b></div>
              <div>Изменение<b>{formatSigned(preview.profit-original.profit)} ₽</b></div></div>
            {preview.cost>adjusted.budget+0.001 && <p className="dc-warning">Не хватает {money(preview.cost-adjusted.budget)} бюджета.</p>}
            {adjusted.loss!==null && preview.worst.profit < -adjusted.loss-0.001 && <p className="dc-warning">При исходных площадях превышен лимит потерь.</p>}
          </>}
          <p>Доступный бюджет — {money(adjusted.budget)}. Изменения урожайности, цен и затрат применяются также к истории для повторной оценки риска.</p>
          {changed && !applied && <p>Выше показаны исходные стратегии. Пересчёт обновит их и обратный расчёт.</p>}
          {!applied && <button className="button" disabled={!changed} onClick={()=>setApplied(true)}>Пересчитать стратегии с учётом риска</button>}
          {applied && plan && <div className="dc-insight"><strong>После пересчёта · {money(plan.profit)}</strong>
            Картофель — {num(plan.potato)} га, пшеница — {num(plan.wheat)} га.
            {preview && <div className="dc-totals">
              <div>Изменение прибыли<b>{formatSigned(plan.profit-preview.profit)} ₽</b></div>
              <div>Худший исход до<b>{money(preview.worst.profit)}</b></div>
              <div>Худший исход после<b>{money(plan.worst.profit)}</b></div>
            </div>}
            {preview && Math.abs(plan.potato-preview.potato)<0.001 && " Выбранное распределение не изменилось."}</div>}
        </section>}
        {plan && farm && <section className="card dc-panel" hidden={panel!==2}>
          <h2>Обратный расчёт</h2>
          <p>Подберём план с минимальными затратами для заданной прибыли, сохраняя площадь и ограничения по бюджету и риску.</p>
          <Goal farm={farm} plan={plan} goal={goal} setGoal={setGoal}/>
        </section>}
        <p className="dc-note">Серия IV · {data.manifest.run_id} · Расчёт от {new Date().toLocaleDateString("ru-RU")}. Предполагается продажа всего сбора. Севооборот и ограничения техники не моделируются.</p>
      </div>
    </div>
  </div>;
}
