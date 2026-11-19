export function AboutContent() {
  return (
    <div className="space-y-4 font-mono text-xs leading-6 text-slate-700">
      <p className="text-sm font-bold uppercase tracking-wide text-ink">
        PulseNews — цифровой агрегатор новостей
      </p>
      <p>
        PulseNews собирает материалы из множества источников в реальном времени,
        устраняет дубликаты, группирует материалы по сюжетным кластерам и формирует
        чистый информационный сигнал без рекламы и навязчивого шума.
      </p>
      <div className="border-l-2 border-acid bg-panel2 p-3 text-fog">
        «Главная цель — предоставить читателю проверенные факты и максимальную прозрачность источников».
      </div>
      <p className="tech normal-case tracking-normal">
        система работает автоматически: сбор по расписанию · дедупликация · анализ тональности
      </p>
    </div>
  )
}

export function ManifestContent() {
  return (
    <div className="space-y-4 font-mono text-xs leading-6 text-slate-700">
      <p className="text-sm font-bold uppercase tracking-wide text-ink">
        Манифест чистого сигнала
      </p>
      <div className="space-y-2.5">
        <p>
          <span className="mr-1.5 font-bold text-acid">[01]</span>
          <strong className="text-ink">Ноль информационного мусора:</strong> новости без кликбейта,
          эмоционального давления и манипуляций.
        </p>
        <p>
          <span className="mr-1.5 font-bold text-acid">[02]</span>
          <strong className="text-ink">Прозрачность источников:</strong> прямые ссылки на
          первоисточники, рейтинги доверия и открытость алгоритмов.
        </p>
        <p>
          <span className="mr-1.5 font-bold text-acid">[03]</span>
          <strong className="text-ink">Контроль у читателя:</strong> вы сами выбираете свои любимые
          теги и скрываете нежелательные источники.
        </p>
        <p>
          <span className="mr-1.5 font-bold text-acid">[04]</span>
          <strong className="text-ink">Скорость и лаконичность:</strong> факты без воды, оперативное
          информирование в удобном формате.
        </p>
      </div>
    </div>
  )
}
