import { useEffect, useState } from "react";

export default function Timeline({
  year,
  onYear,
}: {
  year: number;
  onYear: (y: number, auto?: boolean) => void;
}) {
  const [play, setPlay] = useState(false);
  const [delay, setDelay] = useState(1300);
  useEffect(() => {
    if (!play || year >= 2025) return;
    const t = window.setTimeout(() => {
      if (year === 2024) setPlay(false);
      onYear(year + 1, true);
    }, delay);
    return () => window.clearTimeout(t);
  }, [play, delay, year, onYear]);
  const running = play && year < 2025;
  function select(y: number) {
    setPlay(false);
    onYear(y);
  }
  return (
    <div className="timeline">
      <button
        className="button"
        type="button"
        onClick={() => {
          if (!running && year >= 2025) onYear(2012);
          setPlay(!running);
        }}
      >
        <span
          className={running ? "pause-icon" : "play-icon"}
          aria-hidden="true"
        />
        {running ? "Пауза" : "По годам"}
      </button>
      <div className="time-track">
        <div>
          <span>2012</span>
          <strong>{year === 2026 ? "Прогноз 2026" : "Факт · " + year}</strong>
          <span>2025</span>
        </div>
        <input
          type="range"
          min="2012"
          max="2025"
          value={Math.min(year, 2025)}
          aria-label="Год наблюдения"
          onChange={(e) => select(Number(e.target.value))}
          onClick={(e) => {
            if (year === 2026) select(Number(e.currentTarget.value));
          }}
        />
      </div>
      <select
        aria-label="Скорость воспроизведения"
        value={delay}
        onChange={(e) => setDelay(Number(e.target.value))}
      >
        <option value="2400">0,5×</option>
        <option value="1300">1×</option>
        <option value="650">2×</option>
      </select>
      <button
        className="button secondary"
        onClick={() => select(2026)}
        aria-pressed={year === 2026}
      >
        Прогноз 2026
      </button>
    </div>
  );
}
