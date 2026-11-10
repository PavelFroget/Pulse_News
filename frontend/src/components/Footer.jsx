import { useState } from 'react'
import { ChevronDown, Close } from './Icons'

const ASCII_LOGO = String.raw`
+----------------------------+
|  PULSE//NEWS  ::  v1.0     |
|----------------------------|
|  > signal_locked : TRUE    |
|  > parsers        : ACTIVE |
|  > noise          : KILLED |
|  > mode           : GLITCH |
+----------------------------+
`

const MARQUEE = 'PULSENEWS /// ЦИФРОВОЙ ПУЛЬС /// NO NOISE — ONLY SIGNAL /// '

export default function Footer() {
  const [openSections, setOpenSections] = useState({
    company: false,
    contact: false,
    subscription: false,
    terms: false,
  })

  const [modal, setModal] = useState({ open: false, title: '', content: null })

  const toggleSection = (key) => {
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }))
  }

  const openAboutModal = () => {
    setModal({
      open: true,
      title: 'about://service [ О СЕРВИСЕ ]',
      content: (
        <div className="space-y-4 font-mono text-xs leading-6 text-slate-700">
          <p className="font-bold text-sm text-ink uppercase tracking-wide">PulseNews — Цифровой агрегатор новостей</p>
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
      ),
    })
  }

  const openManifestModal = () => {
    setModal({
      open: true,
      title: 'manifesto://truth [ МАНИФЕСТ ]',
      content: (
        <div className="space-y-4 font-mono text-xs leading-6 text-slate-700">
          <p className="font-bold text-sm text-ink uppercase tracking-wide">Манифест чистого сигнала</p>
          <div className="space-y-2.5">
            <p>
              <span className="font-bold text-acid mr-1.5">[01]</span>
              <strong className="text-ink">Ноль информационного мусора:</strong> новости без кликбейта, эмоционального давления и манипуляций.
            </p>
            <p>
              <span className="font-bold text-acid mr-1.5">[02]</span>
              <strong className="text-ink">Прозрачность источников:</strong> прямые ссылки на первоисточники, рейтинги доверия и открытость алгоритмов.
            </p>
            <p>
              <span className="font-bold text-acid mr-1.5">[03]</span>
              <strong className="text-ink">Контроль у читателя:</strong> вы сами выбираете свои любимые теги и скрываете нежелательные источники.
            </p>
            <p>
              <span className="font-bold text-acid mr-1.5">[04]</span>
              <strong className="text-ink">Скорость и лаконичность:</strong> факты без воды, оперативное информирование в удобном формате.
            </p>
          </div>
        </div>
      ),
    })
  }

  const marqueeRow = (
    <span className="flex shrink-0 items-center" aria-hidden="true">
      {Array.from({ length: 6 }).map((_, index) => (
        <span key={index} className="font-display text-4xl font-bold uppercase leading-none tracking-tight">
          <span className={index % 2 === 0 ? 'text-outline-gray' : 'text-ink/90'}>PulseNews</span>
          <span className="mx-4 text-acid">✕</span>
        </span>
      ))}
    </span>
  )

  return (
    <footer className="relative mt-20 border-t border-line2 bg-panel">
      {/* Giant scrolling wordmark */}
      <div className="marquee border-b border-line py-6" aria-hidden="true">
        <div className="marquee-track">{marqueeRow}{marqueeRow}</div>
      </div>

      <div className="container-page py-12">
        {/* Main 5-column grid: 1.5fr Brand Info + 4 Navigation Columns */}
        <div className="grid gap-8 lg:grid-cols-5">
          {/* Brand & Mission column */}
          <div className="lg:col-span-1.5">
            <p className="tech-acid">sys://about</p>
            <h2 className="mt-2 font-display text-3xl font-bold uppercase leading-[0.95] tracking-tight text-ink">
              Собираем <span className="text-acid">сигнал</span>.<br />
              Убираем шум.
            </h2>
            <p className="mt-3 max-w-sm font-mono text-xs leading-6 text-fog">
              Автоматический агрегатор новостей: сюжетные кластеры и персонализация ленты без информационного мусора.
            </p>
            <pre className="ascii mt-5 text-[9px] text-acid/70 select-none hidden sm:block" aria-hidden="true">
              {ASCII_LOGO}
            </pre>
          </div>

          {/* 1. Компания */}
          <div className="border-t border-line lg:border-t-0 pt-4 lg:pt-0">
            <button
              type="button"
              onClick={() => toggleSection('company')}
              className="flex w-full items-center justify-between text-left lg:pointer-events-none"
            >
              <p className="tech-acid font-bold">nav://компания</p>
              <ChevronDown className={`h-4 w-4 text-dim transition lg:hidden ${openSections.company ? 'rotate-180' : ''}`} />
            </button>
            <ul className={`mt-3 space-y-2 font-mono text-xs text-slate-600 ${openSections.company ? 'block' : 'hidden lg:block'}`}>
              <li>
                <button
                  type="button"
                  onClick={openAboutModal}
                  className="link-brut text-left cursor-pointer"
                >
                  <span aria-hidden="true" className="mr-1 text-acid/70">&gt;&gt;</span>О сервисе
                </button>
              </li>
              <li>
                <button
                  type="button"
                  onClick={openManifestModal}
                  className="link-brut text-left cursor-pointer"
                >
                  <span aria-hidden="true" className="mr-1 text-acid/70">&gt;&gt;</span>Манифест
                </button>
              </li>
            </ul>
          </div>

          {/* 2. Как связаться */}
          <div className="border-t border-line lg:border-t-0 pt-4 lg:pt-0">
            <button
              type="button"
              onClick={() => toggleSection('contact')}
              className="flex w-full items-center justify-between text-left lg:pointer-events-none"
            >
              <p className="tech-acid font-bold">nav://как_связаться</p>
              <ChevronDown className={`h-4 w-4 text-dim transition lg:hidden ${openSections.contact ? 'rotate-180' : ''}`} />
            </button>
            <ul className={`mt-3 space-y-2 font-mono text-xs text-fog ${openSections.contact ? 'block' : 'hidden lg:block'}`}>
              <li>
                <span className="select-none"><span aria-hidden="true" className="mr-1 text-acid/50">&gt;&gt;</span>Telegram-канал</span>
              </li>
              <li>
                <span className="select-none"><span aria-hidden="true" className="mr-1 text-acid/50">&gt;&gt;</span>Служба поддержки</span>
              </li>
              <li>
                <span className="select-none"><span aria-hidden="true" className="mr-1 text-acid/50">&gt;&gt;</span>Для СМИ и партнёров</span>
              </li>
              <li>
                <span className="select-none"><span aria-hidden="true" className="mr-1 text-acid/50">&gt;&gt;</span>Обратная связь</span>
              </li>
            </ul>
          </div>

          {/* 3. Подписка */}
          <div className="border-t border-line lg:border-t-0 pt-4 lg:pt-0">
            <button
              type="button"
              onClick={() => toggleSection('subscription')}
              className="flex w-full items-center justify-between text-left lg:pointer-events-none"
            >
              <p className="tech-acid font-bold">nav://подписка</p>
              <ChevronDown className={`h-4 w-4 text-dim transition lg:hidden ${openSections.subscription ? 'rotate-180' : ''}`} />
            </button>
            <ul className={`mt-3 space-y-2 font-mono text-xs text-fog ${openSections.subscription ? 'block' : 'hidden lg:block'}`}>
              <li>
                <span className="select-none"><span aria-hidden="true" className="mr-1 text-acid/50">&gt;&gt;</span>Тариф Premium</span>
              </li>
              <li>
                <span className="select-none"><span aria-hidden="true" className="mr-1 text-acid/50">&gt;&gt;</span>Экспорт в CSV/JSON</span>
              </li>
              <li>
                <span className="select-none"><span aria-hidden="true" className="mr-1 text-acid/50">&gt;&gt;</span>Отключение рекламы</span>
              </li>
            </ul>
          </div>

          {/* 4. Условия пользования */}
          <div className="border-t border-line lg:border-t-0 pt-4 lg:pt-0">
            <button
              type="button"
              onClick={() => toggleSection('terms')}
              className="flex w-full items-center justify-between text-left lg:pointer-events-none"
            >
              <p className="tech-acid font-bold">nav://условия</p>
              <ChevronDown className={`h-4 w-4 text-dim transition lg:hidden ${openSections.terms ? 'rotate-180' : ''}`} />
            </button>
            <ul className={`mt-3 space-y-2 font-mono text-xs text-fog ${openSections.terms ? 'block' : 'hidden lg:block'}`}>
              <li>
                <span className="select-none"><span aria-hidden="true" className="mr-1 text-acid/50">&gt;&gt;</span>Политика конфиденциальности</span>
              </li>
              <li>
                <span className="select-none"><span aria-hidden="true" className="mr-1 text-acid/50">&gt;&gt;</span>Правила обработки данных</span>
              </li>
              <li>
                <span className="select-none"><span aria-hidden="true" className="mr-1 text-acid/50">&gt;&gt;</span>Правовая информация</span>
              </li>
              <li>
                <span className="select-none"><span aria-hidden="true" className="mr-1 text-acid/50">&gt;&gt;</span>Пользовательское соглашение</span>
              </li>
            </ul>
          </div>
        </div>
      </div>

      <div className="border-t border-line">
        <div className="marquee marquee-reverse py-1.5" aria-hidden="true">
          <div className="marquee-track">
            <span className="shrink-0 pr-8 font-mono text-[10px] uppercase tracking-[0.3em] text-dim">
              {MARQUEE.repeat(3)}
            </span>
            <span className="shrink-0 pr-8 font-mono text-[10px] uppercase tracking-[0.3em] text-dim">
              {MARQUEE.repeat(3)}
            </span>
          </div>
        </div>
      </div>

      <div className="border-t border-line py-4">
        <div className="container-page flex flex-col items-center justify-between gap-2 font-mono text-[10px] uppercase tracking-[0.2em] text-dim sm:flex-row">
          <span>все материалы принадлежат их законным правообладателям</span>
          <span className="text-acid/70">[EOF] · TRANSMISSION_COMPLETE</span>
        </div>
      </div>

      {/* Info Modal for "О сервисе" and "Манифест" */}
      {modal.open && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm"
          onClick={() => setModal({ open: false, title: '', content: null })}
        >
          <div
            className="terminal w-full max-w-lg animate-in fade-in zoom-in-95 duration-150"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="terminal-head">
              <span className="terminal-title">{modal.title}</span>
              <button
                type="button"
                onClick={() => setModal({ open: false, title: '', content: null })}
                className="text-dim hover:text-danger ml-auto text-sm"
                title="Закрыть"
              >
                ✕
              </button>
            </div>
            <div className="p-6">
              {modal.content}
              <div className="mt-6 flex justify-end">
                <button
                  type="button"
                  onClick={() => setModal({ open: false, title: '', content: null })}
                  className="btn-secondary btn-sm"
                >
                  <Close className="h-3.5 w-3.5" /> Закрыть
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </footer>
  )
}
