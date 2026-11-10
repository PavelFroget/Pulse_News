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
    <div className="container-page py-8">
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
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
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
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {items.map((news) => (
              <NewsCard key={news.id} news={news} />
            ))}
          </div>
        )}
      </div>

      {items.length > 0 && (
        <div className="tech mt-8 flex items-center justify-center gap-2">
          <Clock className="h-4 w-4 text-acid" /> история синхронизирована с аккаунтом
        </div>
      )}
    </div>
  )
}
