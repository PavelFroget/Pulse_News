import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import EmptyState from '../components/EmptyState'
import NewsCard from '../components/NewsCard'
import PageHeader from '../components/PageHeader'
import { Bookmark, Download, Sparkles } from '../components/Icons'
import { useAuth } from '../context/AuthContext'
import { fetchMySubscription } from '../api/subscriptions'
import { api, downloadFile, plural } from '../lib/api'
import { subscribeLiveChanges } from '../lib/liveSync'
import { useAutoRefresh } from '../lib/useAutoRefresh'

export default function BookmarksPage() {
  const { user, hasRole } = useAuth()
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [exporting, setExporting] = useState('')
  const [subscription, setSubscription] = useState(null)
  const mountedRef = useRef(false)
  const inFlightRef = useRef(false)
  const pendingRef = useRef(false)
  const canExport = hasRole('admin') || (subscription?.user_id === user?.id &&
    ['active', 'canceled'].includes(subscription?.status))

  useEffect(() => {
    let current = true
    fetchMySubscription(user).then((value) => {
      if (current) setSubscription(value)
    }).catch((err) => { if (current) setError(err.message) })
    return () => { current = false }
  }, [user])

  const load = useCallback(function loadBookmarks(options = {}) {
    const silent = Boolean(options.silent)
    if (inFlightRef.current) {
      pendingRef.current = true
      return
    }
    inFlightRef.current = true
    if (!silent) setLoading(true)
    api('/bookmarks')
      .then((data) => {
        if (!mountedRef.current) return
        setItems(data)
        setError('')
      })
      .catch((err) => {
        if (mountedRef.current && !silent) setError(err.message)
      })
      .finally(() => {
        inFlightRef.current = false
        if (!mountedRef.current) return
        setLoading(false)
        if (pendingRef.current) {
          pendingRef.current = false
          loadBookmarks({ silent: true })
        }
      })
  }, [])

  useEffect(() => {
    mountedRef.current = true
    load()
    return () => {
      mountedRef.current = false
      pendingRef.current = false
    }
  }, [load])

  useEffect(
    () =>
      subscribeLiveChanges((change) => {
        if (change.type === 'bookmark' || change.type === 'news') load({ silent: true })
      }),
    [load],
  )

  useAutoRefresh(() => load({ silent: true }))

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
        eyebrow="Личная коллекция"
        title="Избранное"
        description={`${items.length} ${plural(items.length, 'материал', 'материала', 'материалов')} сохранено. Закладки синхронизируются между устройствами.`}
        actions={
          <div className="flex flex-wrap gap-3 sm:mt-4">
            {canExport ? (
              <>
                <button type="button" onClick={() => exportAs('csv')} disabled={Boolean(exporting) || items.length === 0} className="btn-secondary btn-sm text-base tracking-normal">
                  <Download className="h-4 w-4" /> {exporting === 'csv' ? 'Готовим…' : 'CSV'}
                </button>
                <button type="button" onClick={() => exportAs('json')} disabled={Boolean(exporting) || items.length === 0} className="btn-secondary btn-sm text-base tracking-normal">
                  <Download className="h-4 w-4" /> {exporting === 'json' ? 'Готовим…' : 'JSON'}
                </button>
              </>
            ) : (
              <Link to="/profile" className="btn-secondary btn-sm text-base tracking-normal">
                <Sparkles className="h-4 w-4 text-acid" /> Экспорт на Premium
              </Link>
            )}
          </div>
        }
      />

      {!canExport && (
        <div className="mt-5 flex flex-wrap items-center gap-3 border border-acid/40 bg-brand-50 px-4 py-3">
          <Sparkles className="h-5 w-5 shrink-0 text-acid" />
          <span className="flex-1 font-mono text-lg leading-relaxed text-slate-600">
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
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {[0, 1, 2, 3, 4, 5].map((index) => <div key={index} className="skeleton h-56" />)}
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            title="Закладок пока нет"
            description="Нажмите на иконку закладки в карточке новости, чтобы сохранить материал и вернуться к нему позже."
            action={<Link to="/" className="btn-primary">Перейти в ленту</Link>}
          />
        ) : (
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {items.map((bookmark) => (
              <NewsCard key={bookmark.id} news={bookmark.news} onChange={() => load({ silent: true })} />
            ))}
          </div>
        )}
      </div>

      {items.length > 0 && (
        <div className="tech mt-8 flex items-center text-center justify-center gap-2">
          <Bookmark filled className="h-4 w-4 text-acid" /> всего сохранено: {items.length} / 1000 · storage_ok
        </div>
      )}
    </div>
  )
}
