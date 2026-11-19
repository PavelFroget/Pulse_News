import { Link } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import { ManifestContent } from '../components/InfoContent'

export default function ManifestPage() {
  return (
    <div className="container-page py-10">
      <PageHeader
        eyebrow="manifesto://truth"
        title="Манифест"
        description="Четыре правила, по которым PulseNews собирает, проверяет и отдаёт новости читателю."
      />

      <div className="mt-8 grid gap-5 lg:grid-cols-[minmax(0,1fr)_280px]">
        <article className="card p-6 sm:p-8">
          <ManifestContent />
        </article>

        <aside className="space-y-4">
          <nav aria-label="Разделы манифеста" className="card p-5">
            <p className="tech-acid">// навигация</p>
            <div className="mt-3 flex flex-col gap-2 font-mono text-xs">
              <Link to="/about" className="link-brut">
                <span aria-hidden="true" className="mr-1 text-acid/70">&gt;&gt;</span>
                О сервисе
              </Link>
              <Link to="/contacts" className="link-brut">
                <span aria-hidden="true" className="mr-1 text-acid/70">&gt;&gt;</span>
                Контакты
              </Link>
              <Link to="/legal" className="link-brut">
                <span aria-hidden="true" className="mr-1 text-acid/70">&gt;&gt;</span>
                Правовая информация
              </Link>
            </div>
          </nav>

          <div className="card p-5">
            <p className="tech-acid">// signal</p>
            <p className="mt-3 font-mono text-[11px] leading-5 text-fog">
              Никакого кликбейта, скрытой рекламы и эмоционального давления — только факты
              и проверяемые источники.
            </p>
          </div>
        </aside>
      </div>

      <div className="mt-8 flex flex-wrap gap-3">
        <Link to="/" className="btn-secondary btn-sm">Вернуться в ленту</Link>
        <Link to="/about" className="btn-primary btn-sm">О сервисе</Link>
      </div>
    </div>
  )
}
