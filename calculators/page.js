const $ = id => document.getElementById(id);
const form = document.querySelector("form");
const tabs = document.querySelectorAll("nav button");
const url = new URLSearchParams(location.search);
const region = url.get("region") || "TUL";
let regionName = "";
if (url.get("embedded") === "1" && parent !== window) {
  document.querySelector("header").hidden = true;
  new ResizeObserver(() => parent.postMessage({calculatorHeight: document.body.offsetHeight}, location.origin)).observe(document.body);
}
let tab = ["money", "range"].includes(url.get("calc")) ? url.get("calc") : "harvest";
let facts = [];
let request = 0, pending;
const fmt = (v, unit="", digits=2) => v == null ? "—" :
  new Intl.NumberFormat("ru-RU", {minimumFractionDigits: digits, maximumFractionDigits: digits}).format(v) + (unit ? " " + unit : "");
const rub = v => fmt(v, "₽");
const input = id => $(id).value.trim().replace(/[ \u00a0\u202f]/g,"");
const label = id => $(id).selectedOptions[0].textContent;
function el(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}
function metric(name, value) {
  const line = document.createElement("div");
  line.append(el("dt", name), el("dd", value));
  $("values").append(line);
}
function hero(title, value, subtitle) {
  $("heroLabel").textContent = title;
  $("headline").textContent = value;
  $("subtitle").textContent = subtitle;
}
function show(data) {
  const {forecast:f, harvest:h, economics:e, interval:b} = data;
  $("context").textContent = [label("district"),label("crop"),label("category")].join(" · ");
  $("values").replaceChildren();
  $("scenarios").hidden = true;
  if (tab === "harvest") {
    hero("Ожидаемый валовой сбор",fmt(h.tons,"т"),"Из чего складывается сбор");
    metric("Урожайность по прогнозу",fmt(f.prediction,"т/га",4));
    metric("Уборочная площадь",fmt(data.area_ha,"га"));
    metric("Сбор по истории района",fmt(h.history_tons,"т"));
    metric("Разница с историей",fmt(h.difference_tons,"т"));
    $("explain").textContent = "Сбор равен площади уборки, умноженной на урожайность до округления. " +
      (f.model === "history3" ? "В этой комбинации используется история района, поэтому оценки совпадают." : "В прогноз внесена поправка на осенне-зимнюю погоду.");
  } else if (tab === "money") {
    hero(e.profit < 0 ? "Расчётный убыток" : "Расчётная прибыль",rub(Math.abs(e.profit)),"Экономика хозяйства");
    metric("Валовой сбор",fmt(h.tons,"т"));
    metric("Выручка",rub(e.revenue));
    metric("Затраты с учётом прочих расходов",rub(e.total_cost));
    metric("Прибыль на гектар",fmt(e.profit_ha,"₽/га"));
    metric("Рентабельность затрат",fmt(e.roi_pct,"%"));
    metric("Цена безубыточности",fmt(e.break_even_price,"₽/т"));
    metric("Урожайность безубыточности",fmt(e.break_even_yield,"т/га",3));
    $("explain").textContent = "Предполагается продажа всего сбора по указанной цене. Расходы на гектар умножаются на площадь, прочие расходы добавляются один раз. Тире означает, что показатель не определён.";
  } else {
    if (!b) return error("Для диапазона недостаточно прошлых наблюдений. Валовой сбор и экономика доступны.");
    const [low,,high] = b.scenarios;
    hero("Ориентировочная урожайность",fmt(low.yield_t_ha)+" — "+fmt(high.yield_t_ha,"т/га"),"Три сценария");
    const table = document.createElement("table");
    const head = table.createTHead().insertRow();
    for (const text of ["Сценарий","т/га","Сбор, т",...(e ? ["Прибыль, ₽"] : [])]) head.append(el("th",text));
    const body = table.createTBody();
    b.scenarios.forEach((s,i) => {
      const row = body.insertRow();
      row.append(el("th",["Нижний","Базовый","Верхний"][i]),el("td",fmt(s.yield_t_ha)),el("td",fmt(s.tons)));
      if (e) row.append(el("td",fmt(s.profit)));
    });
    $("scenarios").replaceChildren(table);
    $("scenarios").hidden = false;
    metric("Отклонение от прогноза","± "+fmt(b.width,"т/га",3));
    metric("Попадания в 2024–2025 годах",b.check_n ? b.covered+" из "+b.check_n+" ("+fmt(100*b.covered/b.check_n,"%",1)+")" : "Нет проверки");
    $("explain").textContent = "Берём 80-й процентиль абсолютных ошибок этого метода по региону для выбранной культуры и категории за 2016–2023 годы ("+b.calibration_n+" наблюдений). Вычитаем и прибавляем его к прогнозу, ограничивая минимум нулём. Гарантии попадания для конкретного района нет." + (e ? "" : " Чтобы увидеть прибыль, заполните цену и затраты.");
  }
  $("params").textContent = "Расчёт от " + new Date().toLocaleString("ru-RU") +
    " · Площадь " + input("area") + " га" + (e ? " · Цена " + input("price") + " ₽/т · Затраты " +
    input("cost") + " ₽/га · Прочие расходы " + (input("extra") || "0") + " ₽" : "");
  $("insight").textContent = "При урожайности " + fmt(f.prediction,"т/га") + " и площади " + fmt(data.area_ha,"га") +
    " ожидаемый сбор составит " + fmt(h.tons,"т") + "." +
    (e && e.break_even_yield != null ? " Чтобы покрыть расходы, нужно собрать " + fmt(e.break_even_yield,"т/га") + "." : "") +
    (b ? " Для планирования учтите возможный разброс сбора от " + fmt(b.scenarios[0].tons) + " до " + fmt(b.scenarios[2].tons,"т") + "." : "");
  renderReport(data);
  $("provenance").textContent = "Метод "+f.model+" · История за "+(f.history_n ?? "—")+" из 3 лет · Расчёты выполнены до округления.";
  $("status").hidden = true;
  $("result").classList.remove("pending");
  $("result").removeAttribute("aria-busy");
  $("result").hidden = false;
  $("print").disabled = false;
}
function error(message) {
  $("status").hidden = true;
  $("result").hidden = true;
  $("print").disabled = true;
  $("error").textContent = message;
  $("error").hidden = false;
}
async function calculate(version) {
  const body = {district:$("district").value,crop:$("crop").value,category:$("category").value,area_ha:input("area")};
  if (tab === "money" || (tab === "range" && (input("price") || input("cost") || Number(input("extra"))))) {
    if (!input("price") || !input("cost")) return error("Введите цену и затраты на гектар или выберите учебный пример.");
    body.economics = {price:input("price"),cost_ha:input("cost"),extra:input("extra") || "0"};
  }
  try {
    const response = await fetch("/api/calculators",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    const result = await response.json();
    if (version !== request) return;
    if (!response.ok) return error(result.error);
    show(result);
  } catch {
    if (version === request) error("Расчёт недоступен. Проверьте локальный сервер и обновите страницу.");
  }
}
function refresh() {
  for (const id of ["area","price","cost"]) {
    const slider = $(id+"Slider");
    const v = Number(input(id).replace(",","."));
    slider.max = Math.max(Number(slider.defaultMax), Number.isFinite(v) ? v : 0);
    slider.value = String(v || 0);
  }
  $("report").replaceChildren();
  $("status").textContent = "Выполняем расчёт…";
  $("status").hidden = !$("result").hidden;
  const version = ++request;
  clearTimeout(pending);
  $("print").disabled = true;
  $("error").hidden = true;
  $("result").classList.add("pending");
  $("result").setAttribute("aria-busy","true");
  for (const b of tabs) b.setAttribute("aria-pressed",String(tab === b.dataset.tab));
  $("fin").hidden = tab === "harvest";
  const p = new URLSearchParams();
  for (const id of ["district","category","crop"]) p.set(id,$(id).value);
  p.set("region",region);
  $("back").href = "/?"+p;
  if (parent !== window) p.set("embedded","1");
  p.set("calc",tab);
  history.replaceState(null,"","?"+p);
  pending = setTimeout(()=>calculate(version),140);
}
async function start() {
  if (url.get("demo")==="1") throw Error("Расчёты используют реальные прогнозы. Вернитесь на сайт и выйдите из режима демо.");
  const inventory = await fetch("/data/regions/index.json");
  const regions = inventory.ok ? (await inventory.json()).regions : [{code:"TUL",name:"Тульская область"}];
  if (!regions.some(r=>r.code===region)) throw Error("Регион недоступен");
  for (const r of regions) $("region").add(new Option(r.name,r.code,r.code===region,r.code===region));
  if (url.get("embedded")==="1") $("regionLabel").style.display = "none";
  $("region").onchange = () => {
    url.set("region",$("region").value);
    url.delete("district");
    url.set("category",$("category").value);
    url.set("crop",$("crop").value);
    url.set("calc",tab);
    location.search = url.toString();
  };
  const bundle = region==="TUL" ? null : await (await fetch("/data/regions/"+region+".json")).json();
  const [places,manifest] = bundle ? [bundle.places,bundle.manifest] : await Promise.all(["places","manifest"].map(async k=>{
    const response = await fetch("/data/"+k+".json");
    if (!response.ok) throw Error("Не удалось загрузить данные");
    return response.json();
  }));
  regionName=manifest.region;
  $("regionTitle").textContent=regionName+" / 2026";
  if(bundle) facts=bundle.actuals;
  else try {
    const response = await fetch("/data/actuals.json");
    if (response.ok) {
      const loaded = await response.json();
      if (Array.isArray(loaded)) facts = loaded;
    }
  } catch { /* The forecast and calculations remain available without chart data. */ }
  if (!places.length) throw Error("Нужен завершённый запуск Серии IV. Выберите папку через --run.");
  for (const p of places) $("district").add(new Option(p.name,p.id));
  const suggested = {district:"70504000",crop:"wheat",category:"all"};
  if(bundle){
    const preferred = bundle.forecast.find(f=>f.crop===(url.get("crop")||"wheat") && f.category===(url.get("category")||"all")) || bundle.forecast[0];
    suggested.district=preferred.id;
    if(!url.has("crop")) suggested.crop=preferred.crop;
  }
  for (const id of Object.keys(suggested)) {
    const val = url.get(id) || suggested[id];
    if ([...$(id).options].some(o=>o.value===val)) $(id).value=val;
    else if (url.get(id)) throw Error("Неизвестный параметр. Вернитесь к карте и выберите район.");
    $(id).selectedOptions[0].defaultSelected = true;
  }
  $("run").textContent = regionName+" · Прогноз на "+manifest.forecast_year+" год · Запуск "+manifest.run_id;
  $("status").hidden = true;
  $("app").hidden = false;
  for (const b of tabs) b.onclick = ()=>{tab=b.dataset.tab; refresh()};
  for (const id of ["area","price","cost"]) {
    const slider = $(id+"Slider");
    slider.defaultMax = slider.max;
    slider.oninput = () => { $(id).value = slider.value; };
  }
  form.oninput = event => {
    if (["price","cost","priceSlider","costSlider"].includes(event.target.id)) $("exampleNote").hidden=true;
    refresh();
  };
  form.onsubmit = e=>{e.preventDefault();refresh()};
  form.onreset = ()=>setTimeout(()=>{$("exampleNote").hidden=true;refresh()},0);
  $("print").onclick = ()=>window.print();
  $("example").onclick = ()=>{
    $("price").value="15000"; $("cost").value="40000"; $("extra").value="0";
    $("exampleNote").hidden=false;
    refresh();
  };
  refresh();
}
start().catch(e=>{$("status").textContent=e.message});

// The print view uses the same server response as the visible calculation.
function renderReport({forecast:f, harvest:h, economics:e, interval:b}) {
  const report = $("report");
  report.replaceChildren(el("div","АГРОАНАЛИТИКА     /     "+regionName.toUpperCase()+"     /     "+f.year),
    el("h1",label("district")), el("h2",label("crop")+" · "+label("category")),
    el("p",$("params").textContent),el("strong",$("insight").textContent));
  if (e && !$("exampleNote").hidden) report.append(el("p","Цена и затраты взяты из учебного примера."));
  report.append(el("h3","Урожайность по годам, т/га"));
  const yearly = facts.filter(a=>a.id===f.id && a.crop===f.crop && a.category===f.category);
  const bars = el("div","");
  bars.className = "bars";
  const values = Array.from({length:6},(_,i)=>i===5 ? f.prediction : yearly.find(a=>a.year===f.year-5+i)?.actual);
  const max = Math.max(1,...values.filter(Number.isFinite));
  values.forEach((v,i)=>{
    const col = el("div",""), bar = el("i","");
    bar.style.height = (v == null ? 0 : 78*v/max)+"px";
    col.append(el("b",fmt(v)), bar, el("span",String(f.year-5+i)+(i===5 ? " · прогноз" : "")));
    bars.append(col);
  });
  report.append(bars);
  const table = el("table","");
  function line(...cols) {
    const row = table.insertRow();
    cols.forEach((v,i)=>row.append(el(i ? "td":"th",v)));
  }
  if (b) {
    report.append(el("h3","Сценарии урожая"));
    line("Сценарий","Урожайность, т/га","Сбор, т",...(e?["Прибыль, ₽"]:[]));
    b.scenarios.forEach((s,i)=>line(["Нижний","Базовый","Верхний"][i],fmt(s.yield_t_ha),fmt(s.tons),...(e?[fmt(s.profit)]:[])));
  } else {
    line("Прогноз",fmt(f.prediction,"т/га"),fmt(h.tons,"т"));
    line("По истории",fmt(f.history,"т/га"),fmt(h.history_tons,"т"));
  }
  report.append(table);
  if(e) {
    report.append(el("h3","Экономика хозяйства"),el("p","Выручка "+rub(e.revenue)+" · Расходы "+rub(e.total_cost)+" · Прибыль "+rub(e.profit)),
      el("p","Рентабельность затрат "+fmt(e.roi_pct,"%")+" · Цена безубыточности "+fmt(e.break_even_price,"₽/т")));
  }
  report.append(el("h3","Как читать результат"),
    el("p","Метод "+f.model+". По истории района — "+fmt(f.history,"т/га")+". Прогноз отражает среднюю урожайность муниципалитета. На отдельном поле результат может отличаться."),
    el("p",b ? "Границы основаны на 80-м процентиле абсолютных ошибок по региону за 2016–2023 годы. В 2024–2025 годах в диапазон попали "+b.covered+" из "+b.check_n+" наблюдений." : "Недостаточно данных для оценки диапазона."),
    el("footer",$("run").textContent));
}
