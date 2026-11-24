import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Link } from 'react-router-dom'
import { AboutContent, ManifestContent } from './InfoContent'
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

const INFO_MODALS = {
  about: {
    title: 'about://service [ О СЕРВИСЕ ]',
    href: '/about',
    Content: AboutContent,
  },
  manifest: {
    title: 'manifesto://truth [ МАНИФЕСТ ]',
    href: '/manifest',
    Content: ManifestContent,
  },
}

const SECTIONS = {
  company: {
    title: 'nav://компания',
    label: 'Компания',
  },
  contact: {
    title: 'nav://как_связаться',
    label: 'Как связаться',
  },
  subscription: {
    title: 'nav://подписка',
    label: 'Подписка',
  },
  terms: {
    title: 'nav://условия',
    label: 'Условия пользования',
  },
}

const EXTERNAL_PROPS = {
  target: '_blank',
  rel: 'noopener noreferrer',
}

function Arrow() {
  return (
    <span aria-hidden="true" className="mr-1 text-acid/70">
      &gt;&gt;
    </span>
  )
}

function ExternalLink({ href, label, children }) {
  return (
    <a
      href={href}
      {...EXTERNAL_PROPS}
      aria-label={`${label} (откроется в новой вкладке)`}
      className="link-brut inline-flex items-center gap-1"
    >
      <Arrow />
      {children}
      <span aria-hidden="true" className="text-[9px] text-acid/60">
        ↗
      </span>
    </a>
  )
}

function DisabledItem({ children, note = 'скоро' }) {
  return (
    <li>
      <span
        aria-disabled="true"
        title="Функция пока недоступна"
        className="link-brut-disabled"
      >
        <span aria-hidden="true" className="mr-1 text-acid/30">
          &gt;&gt;
        </span>
        {children}
        <span className="ml-1.5 text-[9px] uppercase tracking-[0.18em] text-dim">
          [{note}]
        </span>
      </span>
    </li>
  )
}

function FooterSection({ sectionKey, openSections, toggleSection, children }) {
  const section = SECTIONS[sectionKey]
  const isOpen = openSections[sectionKey]
  const listId = `footer-${sectionKey}-list`

  return (
    <section aria-label={section.label}>
      <div className="flex items-center justify-between gap-2">
        <p className="tech-acid font-bold">{section.title}</p>
        <button
          type="button"
          onClick={() => toggleSection(sectionKey)}
          className="p-1 text-dim transition hover:text-acid lg:hidden"
          aria-expanded={isOpen}
          aria-controls={listId}
          aria-label={`${isOpen ? 'Свернуть' : 'Развернуть'} раздел «${section.label}»`}
        >
          <ChevronDown className={`h-4 w-4 transition ${isOpen ? 'rotate-180' : ''}`} />
        </button>
      </div>
      <ul
        id={listId}
        className={`mt-3 space-y-2 font-mono text-xs ${isOpen ? 'block' : 'hidden lg:block'}`}
      >
        {children}
      </ul>
    </section>
  )
}

export default function Footer() {
  const [openSections, setOpenSections] = useState({
    company: false,
    contact: false,
    subscription: false,
    terms: false,
  })

  const [modal, setModal] = useState(null)
  const closeButtonRef = useRef(null)
  const lastFocusedRef = useRef(null)

  const toggleSection = (key) => {
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }))
  }

  const openModal = (type) => {
    lastFocusedRef.current = document.activeElement
    setModal(type)
  }

  const closeModal = () => {
    setModal(null)
    if (lastFocusedRef.current && typeof lastFocusedRef.current.focus === 'function') {
      lastFocusedRef.current.focus()
    }
  }

  const closeModalForNavigation = () => {
    setModal(null)
  }

  const handleInfoLinkClick = (type) => (event) => {
    // Оставляем стандартное поведение для Ctrl/Cmd/Shift-клика и средней кнопки:
    // пользователь сможет открыть полную страницу в новой вкладке.
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return
    event.preventDefault()
    openModal(type)
  }

  useEffect(() => {
    if (!modal) return

    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'

    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        setModal(null)
        if (lastFocusedRef.current && typeof lastFocusedRef.current.focus === 'function') {
          lastFocusedRef.current.focus()
        }
      }
    }

    document.addEventListener('keydown', onKeyDown)
    const focusTimer = window.setTimeout(() => closeButtonRef.current?.focus(), 0)

    return () => {
      document.removeEventListener('keydown', onKeyDown)
      document.body.style.overflow = previousOverflow
      window.clearTimeout(focusTimer)
    }
  }, [modal])

  const modalConfig = modal ? INFO_MODALS[modal] : null
  const ModalContent = modalConfig?.Content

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
        {/* Main 5-column grid: Brand Info + 4 Navigation Columns */}
        <div className="grid gap-8 lg:grid-cols-5">
          {/* Brand & Mission column */}
          <div className="lg:col-span-1">
            <p className="tech-acid">sys://about</p>
            <h2 className="mt-2 font-display text-3xl font-bold uppercase leading-[0.95] tracking-tight text-ink">
              Собираем <span className="text-acid">сигнал</span>.<br />
              Убираем шум.
            </h2>
            <p className="mt-3 max-w-sm font-mono text-xs leading-6 text-fog">
              Автоматический агрегатор новостей: сюжетные кластеры и персонализация ленты без информационного мусора.
            </p>
            <pre className="ascii mt-5 hidden select-none text-[9px] text-acid/70 sm:block" aria-hidden="true">
              {ASCII_LOGO}
            </pre>
          </div>

          {/* 1. Компания */}
          <div className="border-t border-line pt-4 lg:border-t-0 lg:pt-0">
            <FooterSection
              sectionKey="company"
              openSections={openSections}
              toggleSection={toggleSection}
            >
              <li>
                <Link
                  to="/about"
                  onClick={handleInfoLinkClick('about')}
                  className="link-brut"
                  aria-haspopup="dialog"
                >
                  <Arrow />О сервисе
                </Link>
              </li>
              <li>
                <Link
                  to="/manifest"
                  onClick={handleInfoLinkClick('manifest')}
                  className="link-brut"
                  aria-haspopup="dialog"
                >
                  <Arrow />Манифест
                </Link>
              </li>
            </FooterSection>
          </div>

          {/* 2. Как связаться */}
          <div className="border-t border-line pt-4 lg:border-t-0 lg:pt-0">
            <FooterSection
              sectionKey="contact"
              openSections={openSections}
              toggleSection={toggleSection}
            >
              <li>
                <ExternalLink href="https://t.me/pulsenews" label="Telegram-канал PulseNews">
                  Telegram-канал
                </ExternalLink>
              </li>
              <li>
                <a
                  href="mailto:support@pulsenews.local"
                  className="link-brut"
                  aria-label="Написать в службу поддержки"
                >
                  <Arrow />Служба поддержки
                </a>
              </li>
              <li>
                <a
                  href="mailto:press@pulsenews.local"
                  className="link-brut"
                  aria-label="Написать в отдел по работе со СМИ и партнёрами"
                >
                  <Arrow />Для СМИ и партнёров
                </a>
              </li>
              <li>
                <Link to="/contacts" className="link-brut">
                  <Arrow />Обратная связь
                </Link>
              </li>
            </FooterSection>
          </div>

          {/* 3. Подписка */}
          <div className="border-t border-line pt-4 lg:border-t-0 lg:pt-0">
            <FooterSection
              sectionKey="subscription"
              openSections={openSections}
              toggleSection={toggleSection}
            >
              <li>
                <Link to="/premium" className="link-brut">
                  <Arrow />Тариф Premium
                </Link>
              </li>
              <DisabledItem>Экспорт в CSV/JSON</DisabledItem>
              <DisabledItem>Отключение рекламы</DisabledItem>
            </FooterSection>
          </div>

          {/* 4. Условия пользования */}
          <div className="border-t border-line pt-4 lg:border-t-0 lg:pt-0">
            <FooterSection
              sectionKey="terms"
              openSections={openSections}
              toggleSection={toggleSection}
            >
              <li>
                <Link to="/privacy" className="link-brut">
                  <Arrow />Политика конфиденциальности
                </Link>
              </li>
              <li>
                <Link to="/data-policy" className="link-brut">
                  <Arrow />Правила обработки данных
                </Link>
              </li>
              <li>
                <Link to="/legal" className="link-brut">
                  <Arrow />Правовая информация
                </Link>
              </li>
              <li>
                <Link to="/terms" className="link-brut">
                  <Arrow />Пользовательское соглашение
                </Link>
              </li>
            </FooterSection>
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
      {modalConfig && createPortal(
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center overflow-y-auto bg-black/80 p-4 backdrop-blur-sm"
          onClick={closeModal}
          role="dialog"
          aria-modal="true"
          aria-labelledby="footer-info-modal-title"
        >
          <div
            className="terminal w-full max-w-lg animate-fade-up"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="terminal-head">
              <span id="footer-info-modal-title" className="terminal-title">
                {modalConfig.title}
              </span>
              <button
                ref={closeButtonRef}
                type="button"
                onClick={closeModal}
                className="ml-auto text-sm text-dim transition hover:text-danger"
                aria-label="Закрыть окно"
                title="Закрыть"
              >
                <Close className="h-4 w-4" />
              </button>
            </div>
            <div className="max-h-[70vh] overflow-y-auto p-6">
              <ModalContent />
              <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
                <Link
                  to={modalConfig.href}
                  onClick={closeModalForNavigation}
                  className="link-brut text-xs"
                >
                  Открыть полную страницу <span aria-hidden="true">→</span>
                </Link>
                <button
                  type="button"
                  onClick={closeModal}
                  className="btn-secondary btn-sm"
                >
                  <Close className="h-3.5 w-3.5" /> Закрыть
                </button>
              </div>
            </div>
          </div>
        </div>,
        document.body,
      )}
    </footer>
  )
}
