import { sections } from "../sections";
import type { Section } from "../sections";

export default function Header({ active, onChange }: { active: Section; onChange: (section: Section) => void }) {
  return <header className="top-header">
    <div className="top-header__inner">
      <div className="brand"><span className="brand-mark" aria-hidden="true">◈</span><div><p className="eyebrow">АГРОАНАЛИТИКА · ТУЛЬСКАЯ ОБЛАСТЬ</p><strong>Калькулятор прогноза урожайности</strong></div></div>
      <nav aria-label="Основная навигация" className="tabs">
        {sections.map((section) => <button key={section.id} type="button" className={active === section.id ? "tab tab--active" : "tab"} aria-current={active === section.id ? "page" : undefined} onClick={() => onChange(section.id)}>{section.label}</button>)}
      </nav>
    </div>
  </header>;
}
