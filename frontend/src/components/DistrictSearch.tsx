import { useId } from "react";
import "./DistrictSearch.css";
export default function DistrictSearch({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const id = useId();
  return <div className="field-search"><label className="field-search__label" htmlFor={id}>Поиск муниципалитета</label>
    <div className="field-search__control"><input id={id} value={value} onChange={(event) => onChange(event.target.value)} placeholder="Введите название" />
      {value && <button type="button" className="field-search__clear" onClick={() => onChange("")} aria-label="Очистить поиск">×</button>}</div></div>;
}
