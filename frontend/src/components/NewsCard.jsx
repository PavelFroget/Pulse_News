import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { api, timeAgo } from '../lib/api'
import { announceBookmarkChange, subscribeLiveChanges } from '../lib/liveSync'
import { Bookmark, Eye, Share } from './Icons'
import ShareModal from './ShareModal'

function ImageFallback({ id }) {
  return (
    <div className="relative flex h-full w-full flex-col justify-between overflow-hidden bg-[#0A0A0A] p-2.5 font-mono text-dim select-none">
      <div className="dither absolute inset-0 opacity-40 pointer-events-none" />
      <div className="relative flex items-center justify-between text-[9px] text-acid/70">
        <span>RAW_{String(id || '0').slice(-3)}</span>
        <span>◈ 1-BIT</span>
      </div>
      <div className="relative my-auto text-center">
        <span className="pixel text-2xl font-bold text-line2 opacity-40">
          [PULSE]
        </span>
      </div>
      <div className="relative flex items-center justify-between text-[8px] uppercase tracking-wider text-dim">
        <span>1-BIT</span>
        <span>SIGNAL_OK</span>
      </div>
    </div>
  )
}

export default function NewsCard({ news, featured = false, onChange }) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [bookmarked, setBookmarked] = useState(Boolean(news.is_bookmarked))
  const [busy, setBusy] = useState(false)
  const [shareOpen, setShareOpen] = useState(false)
  const [error, setError] = useState('')
  const [imgError, setImgError] = useState(false)

  useEffect(() => {
    setBookmarked(Boolean(news.is_bookmarked))
  }, [news.id, news.is_bookmarked])

  useEffect(
    () =>
      subscribeLiveChanges((change) => {
        if (change.type === 'bookmark' && change.newsId === news.id) {
          setBookmarked(Boolean(change.bookmarked))
        }
      }),
    [news.id],
  )

  const toggleBookmark = async (event) => {
    event.preventDefault()
    event.stopPropagation()
    if (!user) {
      navigate(`/auth?next=${encodeURIComponent(location.pathname + location.search)}`)
      return
    }
    setBusy(true)
    setError('')
    try {
      const nextBookmarked = !bookmarked
      if (bookmarked) {
        await api(`/bookmarks/${news.id}`, { method: 'DELETE' })
      } else {
        await api('/bookmarks', { method: 'POST', body: { news_id: news.id } })
      }
      setBookmarked(nextBookmarked)
      announceBookmarkChange(news.id, nextBookmarked)
      onChange?.()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const hasImage = Boolean(news.image_url) && !imgError

  if (featured) {
    return (
      <>
        <article className="card card-hover group relative overflow-hidden">
          {/* corner marks */}
          <span className="absolute left-0 top-0 h-3 w-3 border-l-2 border-t-2 border-acid" aria-hidden="true" />
          <span className="absolute right-0 top-0 h-3 w-3 border-r-2 border-t-2 border-acid" aria-hidden="true" />
          <div className="grid gap-0 md:grid-cols-[1.5fr_1fr]">
            <div className="p-5 sm:p-7">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-2 font-mono text-[11px]">
                <span className="badge-brand">
                  <span aria-hidden="true">&gt;&gt;</span> {news.source?.name}
                </span>
                <span className="text-dim">//</span>
                <span className="text-dim">{timeAgo(news.published_at)}</span>
                <span className="ml-auto hidden text-acid/60 sm:block" aria-hidden="true">SIGNAL_OK</span>
              </div>
              <h2 className="mt-4 font-display text-3xl font-bold uppercase leading-[1.02] tracking-tight text-ink sm:text-4xl">
                <Link to={`/news/${news.id}`} className="rgb-hover transition hover:text-acid">
                  {news.title}
                </Link>
              </h2>
              <p className="mt-3 line-clamp-3 font-mono text-xs leading-6 text-fog">{news.snippet}</p>
              <div className="mt-5 flex flex-wrap items-center gap-2">
                {news.tags?.slice(0, 3).map((tag) => (
                  <Link key={tag.id} to={`/?tag_id=${tag.id}`} className="chip">
                    #{tag.name}
                  </Link>
                ))}
              </div>
              <div className="mt-6 flex flex-wrap items-center gap-2">
                <Link to={`/news/${news.id}`} className="btn-primary btn-sm">
                  Читать материал <span aria-hidden="true">→</span>
                </Link>
                <button type="button" onClick={toggleBookmark} disabled={busy} className="btn-secondary btn-sm">
                  <Bookmark filled={bookmarked} className="h-4 w-4" />
                  {bookmarked ? 'В закладках' : 'В закладки'}
                </button>
                <button type="button" onClick={() => setShareOpen(true)} className="btn-ghost btn-sm">
                  <Share className="h-4 w-4" /> Поделиться
                </button>
              </div>
              {error && <p className="mt-2 font-mono text-[11px] text-danger">{error}</p>}
            </div>
            <div className="relative hidden overflow-hidden border-l border-line2 bg-acid text-black md:block">
              <div className="dither-heavy absolute inset-0 opacity-30" aria-hidden="true" />
              <div className="relative flex h-full flex-col justify-between p-6">
                <div className="flex items-center gap-2 font-mono text-[10px] font-bold uppercase tracking-[0.22em]">
                  <span className="grid h-2 w-2 place-items-center bg-black" aria-hidden="true" />
                  Главное сегодня
                </div>
                <div>
                  <div className="pixel text-6xl leading-none opacity-25" aria-hidden="true">01</div>
                  <p className="mt-4 font-display text-2xl font-bold uppercase leading-tight tracking-tight">
                    Материал дня
                  </p>
                  <p className="mt-2 font-mono text-[10px] font-semibold uppercase tracking-[0.18em] opacity-70">
                    версия_редакции // pulse_feed
                  </p>
                </div>
                <div className="flex items-center gap-4 font-mono text-[11px] font-semibold">
                  <span className="inline-flex items-center gap-1.5"><Eye className="h-4 w-4" /> {news.views_count.toLocaleString('ru-RU')}</span>
                  <span className="inline-flex items-center gap-1.5"><Share className="h-4 w-4" /> share://</span>
                </div>
              </div>
            </div>
          </div>
        </article>
        {shareOpen && <ShareModal news={news} onClose={() => setShareOpen(false)} />}
      </>
    )
  }

  // Regular Card matching Page 4 of Wireframes (Left Image Preview + Right Content)
  return (
    <>
      <article className="card card-hover group relative flex flex-col sm:flex-row p-4 sm:p-5 gap-4 sm:gap-5">
        {/* Left preview image / 1-bit dither placeholder (Page 4 Wireframe) */}
        <div className="relative h-36 sm:h-auto sm:w-40 md:w-44 shrink-0 overflow-hidden border border-line bg-panel2 min-h-[140px]">
          {hasImage ? (
            <img
              src={news.image_url}
              alt={news.title}
              onError={() => setImgError(true)}
              className="h-full w-full object-cover grayscale contrast-125 transition-all duration-300 group-hover:grayscale-0 group-hover:scale-105"
              loading="lazy"
            />
          ) : (
            <ImageFallback id={news.id} />
          )}
        </div>

        {/* Right content column */}
        <div className="flex flex-1 flex-col justify-between min-w-0">
          <div>
            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 font-mono text-[10px]">
              <span className="badge-brand">
                {news.source?.name}
              </span>
              <span className="text-dim">//</span>
              <span className="text-dim">{timeAgo(news.published_at)}</span>
            </div>

            <h3 className="mt-2.5 font-display text-lg font-semibold uppercase leading-[1.08] tracking-tight text-ink">
              <Link to={`/news/${news.id}`} className="rgb-hover transition group-hover:text-acid line-clamp-2">
                {news.title}
              </Link>
            </h3>

            <p className="mt-1.5 line-clamp-2 font-mono text-xs leading-5 text-fog">{news.snippet}</p>

            <div className="mt-3 flex flex-wrap gap-1.5">
              {news.tags?.slice(0, 3).map((tag) => (
                <Link key={tag.id} to={`/?tag_id=${tag.id}`} className="chip px-2 py-0.5 text-[10px]">
                  #{tag.name}
                </Link>
              ))}
            </div>
          </div>

          <div className="mt-3.5 flex items-center justify-between border-t border-line pt-2.5">
            <div className="flex items-center gap-2 font-mono text-[10px] text-dim">
              <span className="inline-flex items-center gap-1">
                <Eye className="h-3 w-3" /> {news.views_count.toLocaleString('ru-RU')}
              </span>
              {news.clickbait_score > 0.6 && <span className="badge-amber">кликбейт</span>}
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={toggleBookmark}
                disabled={busy}
                className={`border p-1.5 transition ${
                  bookmarked
                    ? 'border-acid bg-acid text-black'
                    : 'border-line2 text-dim hover:border-acid hover:text-acid'
                }`}
                aria-label={bookmarked ? 'Убрать из закладок' : 'Добавить в закладки'}
                title={bookmarked ? 'Убрать из закладок' : 'Добавить в закладки'}
              >
                <Bookmark filled={bookmarked} className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setShareOpen(true)}
                className="border border-line2 p-1.5 text-dim transition hover:border-acid hover:text-acid"
                aria-label="Поделиться"
                title="Поделиться"
              >
                <Share className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
        {error && <p className="mt-1 font-mono text-[11px] text-danger">{error}</p>}
      </article>
      {shareOpen && <ShareModal news={news} onClose={() => setShareOpen(false)} />}
    </>
  )
}
