import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import EmptyState from '../components/EmptyState'
import NewsCard from '../components/NewsCard'
import PageHeader from '../components/PageHeader'
import { Bookmark, Download, Sparkles } from '../components/Icons'
import { useAuth } from '../context/AuthContext'
import { fetchMySubscription } from '../api/subscriptions'
import { api, downloadFile, plural } from '../lib/api'

export default function BookmarksPage() {
  const { user, hasRole } = useAuth()
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [exporting, setExporting] = useState('')
  const [subscription, setSubscription] = useState(null)
  const canExport = hasRole('admin') || (subscription?.user_id === user?.id &&
    ['active', 'canceled'].includes(subscription?.status))

  useEffect(() => {
    let current = true
    fetchMySubscription(user).then((value) => {
      if (current) setSubscription(value)
    }).catch((err) => { if (current) setError(err.message) })
    return () => { current = false }
  }, [user])

  const load = () => {
    setLoading(true)
    api('/bookmarks')
      .then(setItems)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  const exportAs = async (format) => {
    setExporting(format)
    setError('')
    try {
      await downloadFile(`/bookmarks/export?format=${format}`, `bookmarks.${format}`)
    } catch (err) {
      setError(err.message)
    } finally {
      setExporting('')
    }
  }

  return (
    <div className="container-page py-8">
      <PageHeader
        eyebrow="Личная коллекция"
        title="Избранное"
        description={`${items.length} ${plural(items.length, 'материал', 'материала', 'материалов')} сохранено. Закладки синхронизируются между устройствами.`}
        actions={
          canExport ? (
            <>
              <button type="button" onClick={() => exportAs('csv')} disabled={Boolean(exporting) || items.length === 0} className="btn-secondary btn-sm">
                <Download className="h-4 w-4" /> {exporting === 'csv' ? 'Готовим…' : 'CSV'}
              </button>
              <button type="button" onClick={() => exportAs('json')} disabled={Boolean(exporting) || items.length === 0} className="btn-secondary btn-sm">
                <Download className="h-4 w-4" /> {exporting === 'json' ? 'Готовим…' : 'JSON'}
              </button>
            </>
          ) : (
            <Link to="/profile" className="btn-secondary btn-sm">
              <Sparkles className="h-4 w-4 text-acid" /> Экспорт на Premium
            </Link>
          )
        }
      />

      {!canExport && (
        <div className="mt-5 flex flex-wrap items-center gap-3 border border-acid/40 bg-brand-50 px-4 py-3">
          <Sparkles className="h-5 w-5 shrink-0 text-acid" />
          <span className="flex-1 font-mono text-xs leading-5 text-slate-600">
            экспорт закладок в CSV/JSON доступен на тарифах Premium и Admin.
          </span>
          <span className="badge-brand">тариф: {user?.role?.name}</span>
        </div>
      )}

      {error && (
        <div className="mt-4 border border-danger/60 bg-rose-50 px-4 py-3 font-mono text-xs text-danger">
          <span className="font-bold">ERR://</span> {error}
        </div>
      )}

      <div className="mt-6">
        {loading ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {[0, 1, 2, 3, 4, 5].map((index) => <div key={index} className="skeleton h-56" />)}
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            title="Закладок пока нет"
            description="Нажмите на иконку закладки в карточке новости, чтобы сохранить материал и вернуться к нему позже."
            action={<Link to="/" className="btn-primary">Перейти в ленту</Link>}
          />
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {items.map((bookmark) => (
              <NewsCard key={bookmark.id} news={bookmark.news} onChange={load} />
            ))}
          </div>
        )}
      </div>

      {items.length > 0 && (
        <div className="tech mt-8 flex items-center justify-center gap-2">
          <Bookmark filled className="h-4 w-4 text-acid" /> всего сохранено: {items.length} / 1000 · storage_ok
        </div>
      )}
    </div>
  )
}
