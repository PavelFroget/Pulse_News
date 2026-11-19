import { Link } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import { AboutContent } from '../components/InfoContent'

export default function AboutPage() {
  return (
    <div className="container-page py-10">
      <PageHeader
        eyebrow="sys://about"
        title="О сервисе"
        description="PulseNews — автоматический агрегатор новостей, который собирает сигнал из множества источников и убирает информационный шум."
      />

      <div className="mt-8 grid gap-5 lg:grid-cols-[minmax(0,1fr)_280px]">
        <article className="card p-6 sm:p-8">
          <AboutContent />
        </article>

        <aside className="space-y-4">
          <nav aria-label="Разделы о сервисе" className="card p-5">
            <p className="tech-acid">// навигация</p>
            <div className="mt-3 flex flex-col gap-2 font-mono text-xs">
              <Link to="/manifest" className="link-brut">
                <span aria-hidden="true" className="mr-1 text-acid/70">&gt;&gt;</span>
                Манифест чистого сигнала
              </Link>
              <Link to="/contacts" className="link-brut">
                <span aria-hidden="true" className="mr-1 text-acid/70">&gt;&gt;</span>
                Контакты
              </Link>
              <Link to="/privacy" className="link-brut">
                <span aria-hidden="true" className="mr-1 text-acid/70">&gt;&gt;</span>
                Политика конфиденциальности
              </Link>
            </div>
          </nav>

          <div className="card p-5">
            <p className="tech-acid">// docs</p>
            <p className="mt-3 font-mono text-[11px] leading-5 text-fog">
              Документация проекта и описание страниц находятся в каталоге{' '}
              <code className="text-acid">info/</code> репозитория.
            </p>
          </div>
        </aside>
      </div>

      <div className="mt-8 flex flex-wrap gap-3">
        <Link to="/" className="btn-secondary btn-sm">Вернуться в ленту</Link>
        <Link to="/manifest" className="btn-primary btn-sm">Читать манифест</Link>
      </div>
    </div>
  )
}
