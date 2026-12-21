const $ = id => document.getElementById(id);
const form = document.querySelector("form");
const tabs = document.querySelectorAll("nav button");
const url = new URLSearchParams(location.search);
let tab = ["money", "range"].includes(url.get("calc")) ? url.get("calc") : "harvest";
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
    $("explain").textContent = "Берём 80-й процентиль абсолютных ошибок этого метода по области для выбранной культуры и категории за 2016–2023 годы ("+b.calibration_n+" наблюдений). Вычитаем и прибавляем его к прогнозу, ограничивая минимум нулём. Гарантии попадания для конкретного района нет." + (e ? "" : " Чтобы увидеть прибыль, заполните цену и затраты.");
  }
  $("provenance").textContent = "Метод "+f.model+" · История за "+(f.history_n ?? "—")+" из 3 лет · Расчёты выполнены до округления.";
  $("result").hidden = false;
  $("print").disabled = false;
}
function error(message) {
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
  const version = ++request;
  clearTimeout(pending);
  $("print").disabled = true;
  $("result").hidden = $("error").hidden = true;
  for (const b of tabs) b.setAttribute("aria-pressed",String(tab === b.dataset.tab));
  $("fin").hidden = tab === "harvest";
  const p = new URLSearchParams();
  for (const id of ["district","category","crop"]) p.set(id,$(id).value);
  $("back").href = "/?"+p;
  p.set("calc",tab);
  history.replaceState(null,"","?"+p);
  pending = setTimeout(()=>calculate(version),140);
}
async function start() {
  if (url.get("demo")==="1") throw Error("Расчёты используют реальные прогнозы. Вернитесь на сайт и выйдите из режима демо.");
  const [places,manifest] = await Promise.all(["places","manifest"].map(async k=>{
    const response = await fetch("/data/"+k+".json");
    if (!response.ok) throw Error("Не удалось загрузить данные");
    return response.json();
  }));
  if (!places.length) throw Error("Нужен завершённый запуск Серии IV. Выберите папку через --run.");
  for (const p of places) $("district").add(new Option(p.name,p.id));
  const suggested = {district:"70504000",crop:"wheat",category:"all"};
  for (const id of Object.keys(suggested)) {
    const val = url.get(id) || suggested[id];
    if ([...$(id).options].some(o=>o.value===val)) $(id).value=val;
    else if (url.has(id)) throw Error("Неизвестный параметр. Вернитесь к карте и выберите район.");
    $(id).selectedOptions[0].defaultSelected = true;
  }
  $("run").textContent = "Тульская область · Прогноз на "+manifest.forecast_year+" год · Запуск "+manifest.run_id;
  $("status").hidden = true;
  $("app").hidden = false;
  for (const b of tabs) b.onclick = ()=>{tab=b.dataset.tab; refresh()};
  form.oninput = refresh;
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
