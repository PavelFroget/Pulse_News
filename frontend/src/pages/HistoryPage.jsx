import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import EmptyState from '../components/EmptyState'
import NewsCard from '../components/NewsCard'
import PageHeader from '../components/PageHeader'
import { Clock } from '../components/Icons'
import { api, plural } from '../lib/api'

export default function HistoryPage() {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = () => {
    setLoading(true)
    api('/users/history')
      .then(setItems)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  return (
    <div className="container-page py-8 [overflow-wrap:anywhere]
      [&_.tech]:text-base [&_.tech]:tracking-normal [&_.tech-acid]:text-base
      [&_.text-xs]:text-lg [&_.btn]:text-base [&_.btn]:tracking-normal
      [&_.badge-brand]:text-base [&_.badge-brand]:tracking-normal
      [&_article]:flex-col [&_article>div:first-child]:h-40 [&_article>div:first-child]:w-full
      [&_article_h3]:text-2xl [&_article_h3]:leading-tight [&_article_p]:leading-relaxed
      [&_article_.font-mono]:text-base [&_article_p.font-mono]:text-lg
      [&_article_.chip]:max-w-full [&_article_.chip]:text-base [&_article_.chip]:py-1
      [&_article_.badge-amber]:text-base [&_article_.badge-amber]:tracking-normal
      [&_article_.border-t]:flex-wrap [&_article_.border-t]:gap-3
      [&_article_.border-t>div]:flex-wrap [&_article_button]:p-2.5">
      <PageHeader
        eyebrow="Журнал активности"
        title="История чтения"
        description={`${items.length} ${plural(items.length, 'материал', 'материала', 'материалов')} просмотрено. Сохраняется до 90 дней с дедупликацией просмотров.`}
      />

      {error && (
        <div className="mt-4 border border-danger/60 bg-rose-50 px-4 py-3 font-mono text-xs text-danger">
          <span className="font-bold">ERR://</span> {error}
        </div>
      )}

      <div className="mt-6">
        {loading ? (
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {[0, 1, 2, 3, 4, 5].map((index) => (
              <div key={index} className="skeleton h-56" />
            ))}
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            title="История пуста"
            description="Здесь появятся материалы, которые вы открывали для чтения."
            action={<Link to="/" className="btn-primary">Перейти в ленту</Link>}
          />
        ) : (
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {items.map((news) => (
              <NewsCard key={news.id} news={news} />
            ))}
          </div>
        )}
      </div>

      {items.length > 0 && (
        <div className="tech mt-8 flex items-center text-center justify-center gap-2">
          <Clock className="h-4 w-4 text-acid" /> история синхронизирована с аккаунтом
        </div>
      )}
    </div>
  )
}
