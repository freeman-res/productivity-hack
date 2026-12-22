import { useState } from "react";
import type { Scope } from "../data/selectors";
import { cropLabels, categoryLabels } from "../data/types";
import { formatNumber as fmt } from "../utils/formatters";
import { downloadCsv } from "../utils/exportCsv";
import { matchesSearch } from "../utils/search";

type Stats = { mean:number|null; mae:number|null; n:number; checks:number };
type Region = { code:string; name:string; stats:Record<string,Stats>; count:number };
export type Atlas = { regions:Region[]; width:number; height:number; paths:Record<string,string> };
const colors = ["#daeac7","#b1d191","#79b086","#408469","#165744"];
const cities:Record<string,string> = {MOW:"Москва", SPE:"Санкт-Петербург"};

export default function Country({atlas,scope,open}:{
  atlas:Atlas; scope:Scope; open:(code:string)=>void;
}) {
  const [field,setField] = useState<"mean"|"mae">("mean");
  const [hover,setHover] = useState("");
  const [search,setSearch] = useState("");
  const [pinned,setPinned] = useState<string[]>([]);
  const [zoom,setZoom] = useState(1);
  const items = atlas.regions.map(r=>({...r,...r.stats[scope.category+"_"+scope.crop]}));
  const byCode = new Map(items.map(r=>[r.code,r]));
  const values = items.flatMap(r=>r[field]===null?[]:[r[field]]).sort((a,b)=>a-b);
  const steps = [1,2,3,4].map(i=>values[Math.floor(values.length*i/5)]);
  const name = (code:string)=>byCode.get(code)?.name ?? cities[code] ?? code;
  const color = (code:string)=>{
    const v=byCode.get(code)?.[field];
    if(v==null) return "#f9faf7";
    const i=steps.filter(s=>v>=s).length;
    return colors[field==="mean"?i:4-i];
  };
  const metric=field==="mean"?"Прогноз 2026":"MAE 2024–2025";
  const label=(code:string)=>{
    const value=byCode.get(code)?.[field];
    return name(code)+" · "+(value==null?"нет данных":fmt(value)+" т/га");
  };
  const visible = items.filter(r=>matchesSearch(r.name,search)).sort((a,b)=>{
    const x=a[field],y=b[field];
    if(x===null||y===null) return Number(x===null)-Number(y===null);
    return field==="mean"? y-x : x-y;
  });
  const selected = items.filter(r=>pinned.includes(r.code));
  function toggle(code:string) {
    setPinned(old=>old.includes(code)?old.filter(x=>x!==code):[...old,code]);
  }
  function exportRows(){
    const rows = selected.length ? selected : visible;
    const columns = ["Регион","Культура","Категория","Прогноз 2026, т/га","Муниципалитетов с прогнозом","MAE 2024–2025, т/га","Наблюдений"];
    downloadCsv("regions_2026.csv",columns,rows.map(r=>({
      [columns[0]]:r.name,[columns[1]]:cropLabels[scope.crop],[columns[2]]:categoryLabels[scope.category],
      [columns[3]]:r.mean,[columns[4]]:r.n,[columns[5]]:r.mae,[columns[6]]:r.checks,
    })));
  }
  return <section className="country">
    <div className="country-head">
      <div><h1>Урожайность по регионам</h1>
        <p>{metric} · {values.length} из {items.length} регионов · {items.reduce((s,r)=>s+(field==="mean"?r.n:r.checks),0).toLocaleString("ru-RU")} {field==="mean"?"прогнозов":"наблюдений"}</p>
      </div>
      <div className="actions">
        <button className="button secondary" onClick={exportRows}>CSV {pinned.length?"сравнения":"регионов"}</button>
      </div>
    </div>
    <div className="country-grid">
      <section className="card country-map">
        <div className="country-tabs">
          <button aria-pressed={field==="mean"} onClick={()=>setField("mean")}>Прогноз 2026</button>
          <button aria-pressed={field==="mae"} onClick={()=>setField("mae")}>Ошибка за 2024–2025</button>
        </div>
        <div className="country-info" aria-live="polite">{hover?label(hover):"Выберите регион на карте или в списке"}</div>
        <div className="country-scroll" key={zoom}>
          <svg width={zoom*100+"%"} viewBox={[-10,-10,atlas.width+20,atlas.height+20].join(" ")} aria-label="Карта России" onMouseLeave={()=>setHover("")}>
            {Object.entries(atlas.paths).map(([code,path])=>
              <path key={code} d={path} fillRule="evenodd" fill={color(code)}
                className={pinned.includes(code)?"pinned":""}
                role={byCode.has(code)?"button":"img"} aria-label={label(code)}
                tabIndex={byCode.has(code)?0:-1}
                onMouseEnter={()=>setHover(code)} onFocus={()=>setHover(code)}
                onClick={()=>byCode.has(code)&&open(code)}
                onKeyDown={e=>{if(byCode.has(code)&&(e.key==="Enter"||e.key===" ")){e.preventDefault();open(code)}}}>
                <title>{label(code)}</title>
              </path>)}
          </svg>
        </div>
        <div className="country-key">
          {values.length>0&&<><span>т/га</span>{colors.map((c,i)=><span key={c}><i style={{background:field==="mean"?c:colors[4-i]}}/>{i===0?"< "+fmt(steps[0]):i===4?"≥ "+fmt(steps[3]):fmt(steps[i-1])+"–"+fmt(steps[i])}</span>)}</>}
          <span><i style={{background:"white"}}/>Нет данных</span>
          <button type="button" onClick={()=>setZoom(zoom===1?2:1)}>{zoom===1?"Увеличить":"Вся карта"}</button>
        </div>
        <p className="muted">{field==="mean"?"Среднее по муниципалитетам с прогнозом, без весов по площади.":"Средняя абсолютная ошибка прогноза. Чем меньше значение, тем точнее прогноз на проверочных данных."} Границы · geoBoundaries 2017, © OpenStreetMap.</p>
      </section>
      <section className="card ranking">
        <h2>Сравнение регионов</h2>
        <label className="control-label"><input aria-label="Найти регион" placeholder="Найти регион" value={search} onChange={e=>setSearch(e.target.value)}/></label>
        <p>Отметьте до четырёх регионов · {pinned.length}/4</p>
        <div className="rank-list">
          {visible.map(r=><div key={r.code} className={hover===r.code?"rank active":"rank"}
              onMouseEnter={()=>setHover(r.code)} onMouseLeave={()=>setHover("")}>
            <input type="checkbox" aria-label={"Сравнить · "+r.name} disabled={pinned.length>=4&&!pinned.includes(r.code)} checked={pinned.includes(r.code)} onChange={()=>toggle(r.code)}/>
            <button type="button" onClick={()=>open(r.code)}><span>{r.name}</span><b>{fmt(r[field])}</b></button>
          </div>)}
          {!visible.length&&<p>Регион не найден</p>}
        </div>
      </section>
    </div>
    {!!selected.length&&<div className="card region-compare">
      <div className="country-head"><h2>Сравнение · {cropLabels[scope.crop]}</h2><button className="button secondary" onClick={()=>setPinned([])}>Очистить</button></div>
      <table><thead><tr><th>Регион</th><th>Прогноз 2026, т/га</th><th>Муниципалитеты</th><th>MAE, т/га</th><th>Наблюдения за 2024–2025</th></tr></thead>
      <tbody>{selected.map(r=><tr key={r.code}><td><button className="sort-button" onClick={()=>open(r.code)}>{r.name}</button></td><td>{fmt(r.mean)}</td><td>{r.n} из {r.count}</td><td>{fmt(r.mae)}</td><td>{r.checks}</td></tr>)}</tbody></table>
    </div>}
  </section>;
}
