import { sections } from "../sections";
import type { Section } from "../sections";

export default function Header({ active, onChange }: { active: Section; onChange: (section: Section) => void }) {
  return <header className="top-header">
    <div className="top-header__inner">
      <div><p className="eyebrow">Тульская область · 2026</p><strong>Калькулятор прогноза урожайности</strong></div>
      <nav aria-label="Основная навигация" className="tabs">
        {sections.map((section) => <button key={section.id} type="button" className={active === section.id ? "tab tab--active" : "tab"} aria-current={active === section.id ? "page" : undefined} onClick={() => onChange(section.id)}>{section.label}</button>)}
        <button type="button" className="tab" onClick={() => location.assign("/calculators/" + location.search)}>Калькуляторы</button>
      </nav>
    </div>
  </header>;
}
