import type { Category, DataBundle } from "../data/types";
import { valid } from "./metrics";

export type Pair = [number, number];
export type Season = { year: number; yields: Pair };
export type Farm = {
  area: number; budget: number; loss: number | null;
  price: Pair; cost: Pair; season: Season; history: Season[];
};
export type Shock = { yieldDrop: number; priceDrop: number; costRise: number; budgetDrop: number; year: number };

export function seasons(data: DataBundle, id: string, category: Category) {
  const match = (r: {id:string;category:Category}) => r.id === id && r.category === category;
  const facts = data.actuals.filter(match);
  const year = data.manifest.forecast_year;
  const forecast = data.forecast.filter(r => match(r) && r.year === year);
  function pair(y: number): Season | null {
    const values = (["potato","wheat"] as const).map(crop => y === year
      ? forecast.find(f => f.crop === crop)?.prediction
      : facts.find(a => a.year === y && a.crop === crop)?.actual);
    const [p,w] = values;
    return valid(p) && valid(w) ? { year:y, yields:[p,w] } : null;
  }
  const years = [...new Set(facts.map(a=>a.year))].filter(y=>y<year).sort((a,b)=>a-b);
  return {season:pair(year), history:years.map(pair).filter((s):s is Season=>s!==null)};
}

export function stress(f: Farm, s: Shock): Farm {
  const scale = (pair:Pair, pct:number):Pair => [pair[0]*(100+pct)/100, pair[1]*(100+pct)/100];
  const adjust = (season:Season):Season => ({...season, yields:scale(season.yields,-s.yieldDrop)});
  const chosen = f.history.find(h=>h.year===s.year) ?? f.season;
  return {...f, price:scale(f.price,-s.priceDrop), cost:scale(f.cost,s.costRise),
    budget:f.budget*(100-s.budgetDrop)/100, season:adjust(chosen), history:f.history.map(adjust)};
}

export function evaluate(f: Farm, potato: number) {
  const wheat = (Math.round(f.area*100)-Math.round(potato*100))/100;
  const cost = potato*f.cost[0]+wheat*f.cost[1];
  function result(s: Season) {
    const tons: Pair = [potato*s.yields[0], wheat*s.yields[1]];
    const revenue = tons[0]*f.price[0]+tons[1]*f.price[1];
    return {year:s.year, tons, revenue, profit:revenue-cost};
  }
  const current = result(f.season);
  const past = f.history.map(result);
  const worst = past.reduce((a,b)=>a.profit<=b.profit?a:b,current);
  return {potato,wheat,cost,...current,past,worst};
}
export type Plan = ReturnType<typeof evaluate>;

// Each constraint is affine in the area planted with potatoes (hundredths of a hectare).
// Intersect the feasible intervals, then maximize the concave lower envelope.
export function solve(f: Farm, target?: number) {
  const size = Math.round(f.area*100);
  const at = (i:number) => evaluate(f,i/100);
  const left = at(0), right = at(size);
  let lo=0, hi=size;
  function requireAtLeast(a:number,b:number,limit:number) {
    if (Math.min(a,b) >= limit) return;
    if (Math.max(a,b) < limit) { hi=-1; return; }
    const cut = size*((limit-a)/(b-a));
    if (b>a) lo=Math.max(lo,Math.ceil(cut-1e-8));
    else hi=Math.min(hi,Math.floor(cut+1e-8));
  }
  requireAtLeast(-left.cost,-right.cost,-f.budget);
  if (lo>hi) return {error:"budget" as const, minimum:Math.min(left.cost,right.cost)};
  if (f.loss !== null) {
    requireAtLeast(left.profit,right.profit,-f.loss);
    left.past.forEach((v,i)=>requireAtLeast(v.profit,right.past[i].profit,-f.loss!));
  }
  if (lo>hi) return {error:"risk" as const};
  const earning = right.profit>=left.profit ? hi : lo;
  const income = at(earning);
  let a=lo, b=hi;
  while (a<b) {
    const mid=Math.floor((a+b)/2);
    const diff=at(mid+1).worst.profit-at(mid).worst.profit;
    if (diff>0 || (diff===0 && earning===hi)) a=mid+1;
    else b=mid;
  }
  const safe=at(a);
  const balanced=at(Math.round((a+earning)/2));
  if (target !== undefined) requireAtLeast(left.profit,right.profit,target);
  const goal = target !== undefined && lo<=hi ? at(right.cost>=left.cost ? lo : hi) : null;
  return {plans:[safe,balanced,income],goal};
}

export function thresholds(f:Farm, p:Plan, target:number, index:0|1) {
  const other = index===0 ? 1 : 0;
  const area = index===0 ? p.potato : p.wheat;
  const needed = Math.max(0,target+p.cost-p.tons[other]*f.price[other]);
  return {
    price: p.tons[index]>0 ? needed/p.tons[index] : null,
    yield: area*f.price[index]>0 ? needed/(area*f.price[index]) : null,
  };
}
