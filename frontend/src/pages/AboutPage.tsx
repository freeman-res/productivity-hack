import type { Manifest } from "../data/types";

export default function AboutPage({ manifest }: { manifest: Manifest }) {
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>О данных</h1>
          <p>Серия IV · методика и ограничения</p>
        </div>
      </div>

      <div className="stack">
        <section className="card about-card">
          <h2>Источники данных</h2>

          <ul>
            <li>Муниципальная статистика урожайности 2007–2025.</li>
            <li>Характеристики почв.</li>
            <li>Осенне-зимние погодные данные сентября–марта.</li>
          </ul>

          <p>
            Единица наблюдения: муниципалитет × культура × категория хозяйства ×
            год. Значения отражают среднюю урожайность, а не прогноз отдельного
            поля.
          </p>
        </section>

        <section className="card about-card">
          <h2>Правила отбора устойчивости</h2>

          <dl className="definition">
            <dt>
              <code>history3</code>
            </dt>

            <dd>
              История района за три года. Используется для картофеля там, где
              этот метод выбран по результатам отбора.
            </dd>

            <dt>
              <code>delta_winter</code>
            </dt>

            <dd>
              Историческая основа и вклад осенне-зимней погоды. Используется для
              пшеницы при выборе этой модели.
            </dd>
          </dl>

          <p>
            Фактически выбранный метод берётся из поля model, не определяется
            только названием культуры.
          </p>
        </section>

        <section className="card about-card">
          <h2>Резервный режим Lag-2</h2>

          <p>
            При проверке подставляется история из поля lag2_history,
            рассчитанная с дополнительным временным отставанием. Это позволяет
            оценить чувствительность к доступности свежей статистики. При
            отсутствии этого поля режим отключён.
          </p>
        </section>

        <section className="card about-card">
          <h2>Границы применимости</h2>

          <p>
            Предсезонный прогноз не учитывает события будущего лета, включая
            заморозки и засуху, а также все особенности отдельного поля, сорта и
            агротехники. Результаты прошлых лет не гарантируют точность нового
            сезона.
          </p>
        </section>

        <section className="card about-card">
          <h2>Версия данных</h2>

          <dl className="definition">
            <dt>run_id</dt>
            <dd>{manifest.run_id ?? "Не предоставлен"}</dd>

            <dt>Дата сборки</dt>
            <dd>{manifest.generated_at ?? "Не предоставлена"}</dd>

            <dt>Версия схемы</dt>
            <dd>{manifest.schema_version ?? "Не предоставлена"}</dd>

            <dt>Регион</dt>
            <dd>{manifest.region}</dd>
          </dl>
        </section>
      </div>
    </>
  );
}
