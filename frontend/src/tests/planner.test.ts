import { describe, expect, it } from "vitest";
import { evaluate, seasons, solve, stress, thresholds, type Farm } from "../utils/planner";
import { demoData } from "../data/demo";

const f: Farm = {
  area: 10, budget: 1000, loss: null, price: [10,10], cost:[6,2],
  season:{year:2026,yields:[3,1]},
  history:[{year:2024,yields:[0,2]},{year:2025,yields:[2,0]}]
};

describe("планирование посевов",()=>{
  it("находит пересечение двух худших сезонов и максимум прибыли",()=>{
    const result=solve(f);
    expect(result.plans?.map(p=>p.potato)).toEqual([5,7.5,10]);
    expect(result.plans?.[0].worst.profit).toBe(60);
    expect(result.plans?.[2].profit).toBe(240);
  });
  it("проверяет обе границы бюджета и лимит потерь",()=>{
    expect(solve({...f,budget:19}).error).toBe("budget");
    expect(solve({...f,budget:20}).plans?.[2].potato).toBe(0);
    expect(solve({...f,budget:20,loss:0}).error).toBe("risk");
    expect(solve({...f,loss:0}).plans?.[2].potato).toBe(7.5);
    expect(solve({...f,cost:[2,6],budget:20}).plans?.[0].potato).toBe(10);
  });
  it("находит самый дешёвый план для цели, различает равенство и недобор",()=>{
    expect(solve(f,160).goal?.potato).toBe(5);
    expect(solve(f,160.01).goal?.potato).toBe(5.01);
    expect(solve(f,240).goal?.potato).toBe(10);
    expect(solve(f,240.01).goal).toBeNull();
    expect(thresholds(f,evaluate(f,5),160,0)).toEqual({price:10,yield:3});
    expect(thresholds(f,evaluate(f,0),160,0)).toEqual({price:null,yield:null});
  });
  it("сочетает шоки с парными значениями одного года, сохраняя исходные данные",()=>{
    const changed=stress(f,{year:2024,yieldDrop:30,priceDrop:25,budgetDrop:20,costRise:20});
    expect(changed.season.yields).toEqual([0,1.4]);
    expect(changed.budget).toBe(800);
    expect(changed.price[0]).toBe(7.5);
    expect(changed.cost[0]).toBe(7.2);
    expect(f.history[0].yields).toEqual([0,2]);
  });
  it("не заменяет пропуски нулями",()=>{
    const d=demoData();
    const id=d.places[0].id;
    d.forecast=d.forecast.filter(r=>r.crop!=="potato");
    d.actuals=d.actuals.filter(r=>r.year!==2025 || r.crop!=="wheat");
    const result=seasons(d,id,"all");
    expect(result.season).toBeNull();
    expect(result.history.map(h=>h.year)).not.toContain(2025);
  });
  it("совпадает с полным перебором на малых площадях",()=>{
    for (let k=1;k<=90;k++){
      const farm: Farm={...f,area:1,budget:k%11,loss:k%3===0?null:k%7,price:[k%13,k%17],cost:[k%8,k%9]};
      const target=k%19;
      const r=solve(farm,target);
      const feasible=Array.from({length:101},(_,i)=>evaluate(farm,i/100))
        .filter(p=>p.cost<=farm.budget+1e-8 && (farm.loss===null||p.worst.profit>=-farm.loss-1e-8));
      if(!feasible.length){expect(r.error).toBeTruthy();continue}
      expect(r.plans?.[0].worst.profit).toBeCloseTo(Math.max(...feasible.map(p=>p.worst.profit)),7);
      expect(r.plans?.[2].profit).toBeCloseTo(Math.max(...feasible.map(p=>p.profit)),7);
      const goals=feasible.filter(p=>p.profit>=target-1e-8);
      if(goals.length) expect(r.goal?.cost).toBeCloseTo(Math.min(...goals.map(p=>p.cost)),7);
      else expect(r.goal).toBeNull();
    }
  });
});
