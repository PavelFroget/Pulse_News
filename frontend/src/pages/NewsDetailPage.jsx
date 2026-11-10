import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import NewsCard from '../components/NewsCard'
import ShareModal from '../components/ShareModal'
import {
  ArrowLeft,
  Bookmark,
  Calendar,
  Clock,
  ExternalLink,
  Eye,
  Globe,
  Share,
} from '../components/Icons'
import { useAuth } from '../context/AuthContext'
import { api, formatDate, plural, timeAgo } from '../lib/api'

function readingTime(content) {
  const words = (content || '').split(/\s+/).filter(Boolean).length
  return Math.max(1, Math.round(words / 180))
}

export default function NewsDetailPage() {
  const { id } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [news, setNews] = useState(null)
  const [similar, setSimilar] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [bookmarked, setBookmarked] = useState(false)
  const [shareOpen, setShareOpen] = useState(false)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    Promise.all([api(`/news/${id}`), api(`/news/${id}/similar?limit=3`).catch(() => [])])
      .then(([detail, related]) => {
        if (cancelled) return
        setNews(detail)
        setBookmarked(Boolean(detail.is_bookmarked))
        setSimilar(related)
        document.title = `${detail.title} — PulseNews`
      })
      .catch((err) => {
        if (!cancelled) setError(err.status === 404 ? 'Новость не найдена или удалена' : err.message)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [id])

  useEffect(() => () => { document.title = 'PulseNews — агрегатор новостей' }, [])

  const toggleBookmark = async () => {
    if (!user) {
      navigate(`/auth?next=${encodeURIComponent(location.pathname)}`)
      return
    }
    try {
      if (bookmarked) {
        await api(`/bookmarks/${news.id}`, { method: 'DELETE' })
        setBookmarked(false)
      } else {
        await api('/bookmarks', { method: 'POST', body: { news_id: news.id } })
        setBookmarked(true)
      }
    } catch (err) {
      setError(err.message)
    }
  }

  if (loading) {
    return (
      <div className="container-page py-10">
        <div className="mx-auto max-w-4xl space-y-4">
          <div className="skeleton h-5 w-40" />
          <div className="skeleton h-12 w-full" />
          <div className="skeleton h-12 w-2/3" />
          <div className="skeleton h-64 w-full" />
        </div>
      </div>
    )
  }

  if (error || !news) {
    return (
      <div className="container-page py-20">
        <div className="mx-auto max-w-lg text-center">
          <p className="glitch font-display text-8xl font-bold text-outline" data-text="404">404</p>
          <h1 className="mt-4 font-display text-2xl font-bold uppercase">{error || 'Новость не найдена'}</h1>
          <p className="mt-2 font-mono text-xs leading-6 text-fog">Возможно, материал был удалён или ссылка устарела.</p>
          <Link to="/" className="btn-primary mt-6">Вернуться в ленту</Link>
        </div>
      </div>
    )
  }

  const paragraphs = (news.content || news.snippet || '').split(/\n{2,}/).filter(Boolean)

  return (
    <div className="container-page py-6 sm:py-8">
      <button type="button" onClick={() => navigate(-1)} className="btn-ghost btn-sm -ml-2 mb-5">
        <ArrowLeft className="h-4 w-4" /> <span aria-hidden="true">&lt;&lt;</span> Назад
      </button>

      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_340px]">
        <article>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2 font-mono text-[11px]">
            <span className="badge-brand">
              <span aria-hidden="true">&gt;&gt;</span> {news.source?.name}
            </span>
            <span className="text-dim">//</span>
            <span className="inline-flex items-center gap-1.5 text-dim">
              <Calendar className="h-3.5 w-3.5" /> {formatDate(news.published_at)}
            </span>
            <span className="ml-auto hidden text-acid/50 sm:block" aria-hidden="true">doc_id:{news.id}</span>
          </div>

          <h1
            className="glitch rgb-hover mt-5 font-display text-4xl font-bold uppercase leading-[0.98] tracking-tight text-ink sm:text-5xl"
            data-text={news.title}
          >
            {news.title}
          </h1>

          <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2 border-y border-line2 py-3 font-mono text-[11px] text-fog">
            <span className="inline-flex items-center gap-1.5"><Eye className="h-4 w-4 text-acid/70" /> {news.views_count.toLocaleString('ru-RU')} просмотров</span>
            <span className="inline-flex items-center gap-1.5"><Clock className="h-4 w-4 text-acid/70" /> {readingTime(news.content)} мин чтения</span>
            <span className="inline-flex items-center gap-1.5"><Globe className="h-4 w-4 text-acid/70" /> {news.language_code?.toUpperCase()}</span>
            {news.region && <span className="border border-line2 px-2 py-0.5 uppercase tracking-wider">{news.region.name}</span>}
          </div>

          <div className="mt-5 flex flex-wrap items-center gap-2">
            <button type="button" onClick={toggleBookmark} className={bookmarked ? 'btn-primary' : 'btn-secondary'}>
              <Bookmark filled={bookmarked} className="h-4 w-4" />
              {bookmarked ? 'В закладках' : 'Сохранить в закладки'}
            </button>
            <button type="button" onClick={() => setShareOpen(true)} className="btn-secondary">
              <Share className="h-4 w-4" /> Поделиться
            </button>
            <a href={news.original_url} target="_blank" rel="noreferrer" className="btn-ghost ml-auto text-acid">
              Первоисточник <ExternalLink className="h-4 w-4" />
            </a>
          </div>

          {/* Large Article Image / Media Gallery Slider (Page 5 Wireframe) */}
          <div className="relative mt-7 overflow-hidden border-2 border-line2 bg-panel2">
            <div className="relative h-64 sm:h-96 w-full overflow-hidden bg-black flex items-center justify-center">
              {news.image_url ? (
                <img
                  src={news.image_url}
                  alt={news.title}
                  className="h-full w-full object-cover grayscale contrast-125 hover:grayscale-0 transition-all duration-300"
                />
              ) : (
                <div className="relative flex h-full w-full flex-col justify-between p-6 font-mono text-dim select-none bg-[#090909]">
                  <div className="dither absolute inset-0 opacity-40 pointer-events-none" />
                  <div className="relative flex items-center justify-between text-xs text-acid">
                    <span>MEDIA_STREAM // ARTICLE</span>
                    <span>SIGNAL_LOCKED</span>
                  </div>
                  <div className="relative text-center my-auto">
                    <p className="pixel text-4xl text-line2 opacity-40">PULSE//MEDIA</p>
                    <p className="tech mt-2 text-fog">иллюстрация к материалу</p>
                  </div>
                  <div className="relative flex items-center justify-between text-[10px] text-dim">
                    <span>1-BIT_DITHER</span>
                    <span>ORIGINAL_PHOTO_OK</span>
                  </div>
                </div>
              )}

              {/* Slider dots pagination (Page 5 Wireframe: "...") */}
              <div className="absolute bottom-3 left-1/2 -translate-x-1/2 flex items-center gap-2 bg-black/85 border border-line2 px-3 py-1.5 select-none">
                <span className="h-2 w-2 bg-acid" />
                <span className="h-2 w-2 bg-line2" />
                <span className="h-2 w-2 bg-line2" />
                <span className="tech ml-1 text-[9px] text-acid">01/03</span>
              </div>
            </div>
          </div>

          <div className="prose-news mt-8">
            {paragraphs.map((paragraph, index) => (
              <p key={index}>{paragraph}</p>
            ))}
          </div>

          {news.is_explicit && (
            <div className="mt-6 border border-warn/60 bg-amber-50 p-4 font-mono text-xs leading-6 text-warn">
              <span className="font-bold">WARN://18+</span> — материал содержит чувствительный контент.
            </div>
          )}

          <div className="mt-8 flex flex-wrap items-center gap-2 border-t border-line2 pt-5">
            <span className="tech">tags:</span>
            {news.tags?.map((tag) => (
              <Link key={tag.id} to={`/?tag_id=${tag.id}`} className="chip">
                #{tag.name}
              </Link>
            ))}
          </div>

          <div className="relative mt-8 overflow-hidden border-2 border-acid bg-acid p-6 text-black">
            <div className="dither-heavy absolute inset-0 opacity-20" aria-hidden="true" />
            <div className="relative flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
              <div>
                <p className="pixel text-[10px] opacity-70">original_source</p>
                <p className="mt-2 font-display text-2xl font-bold uppercase leading-none tracking-tight">
                  Читать полностью на {news.source?.name}
                </p>
                <p className="mt-2 font-mono text-[11px] font-semibold uppercase tracking-[0.14em] opacity-60">
                  переход к первоисточнику по прямой ссылке
                </p>
              </div>
              <a
                href={news.original_url}
                target="_blank"
                rel="noreferrer"
                className="btn border-2 border-black bg-black text-acid hover:-translate-x-0.5 hover:-translate-y-0.5 hover:shadow-[5px_5px_0_0_#080808]"
              >
                Перейти <ExternalLink className="h-4 w-4" />
              </a>
            </div>
          </div>
        </article>

        <aside className="space-y-5">
          <div className="card p-5">
            <p className="tech-acid">source://info</p>
            <h2 className="mt-2 font-display text-2xl font-bold uppercase leading-none tracking-tight text-ink">
              {news.source?.name}
            </h2>
            <p className="mt-2 font-mono text-[11px] text-fog">
              {news.source?.type === 'telegram' ? 'Telegram-канал' : 'Онлайн-издание'} · {news.source?.geo_scope}
            </p>
            <div className="mt-3 flex items-center gap-2">
              <span className="badge-accent">рейтинг {Math.round((news.source?.source_quality_score || 0.8) * 100)}%</span>
            </div>
            <a href={news.original_url} target="_blank" rel="noreferrer" className="btn-secondary btn-sm mt-4 w-full">
              Открыть источник <ExternalLink className="h-3.5 w-3.5" />
            </a>
          </div>

          {news.cluster_id && similar.length > 0 && (
            <div className="card p-5">
              <p className="tech-acid">cluster://{news.cluster_id}</p>
              <h2 className="mt-2 font-display text-lg font-bold uppercase tracking-tight text-ink">Сюжет</h2>
              <p className="mt-1 font-mono text-[10px] text-dim">другие материалы о событии</p>
              <div className="mt-3 space-y-2">
                {similar.map((item) => (
                  <Link
                    key={item.id}
                    to={`/news/${item.id}`}
                    className="block border border-line bg-panel2 p-3 transition hover:border-acid"
                  >
                    <p className="line-clamp-2 font-mono text-xs font-medium leading-5 text-slate-600">{item.title}</p>
                    <p className="mt-1.5 font-mono text-[10px] uppercase tracking-wider text-dim">
                      {item.source?.name} · {timeAgo(item.published_at)}
                    </p>
                  </Link>
                ))}
              </div>
            </div>
          )}

          <div className="card p-5">
            <p className="tech-acid">related://feed</p>
            <h2 className="mt-2 font-display text-lg font-bold uppercase tracking-tight text-ink">Похожие материалы</h2>
            <div className="mt-3 space-y-3">
              {similar.length === 0 && <p className="font-mono text-[11px] text-dim">пока нет похожих материалов.</p>}
              {similar.map((item) => (
                <Link key={item.id} to={`/news/${item.id}`} className="group block border-b border-line pb-3 last:border-0 last:pb-0">
                  <p className="line-clamp-2 font-mono text-xs font-medium leading-5 text-slate-600 group-hover:text-acid">{item.title}</p>
                  <p className="mt-1 font-mono text-[10px] uppercase tracking-wider text-dim">
                    {item.source?.name || 'Материал'} · {timeAgo(item.published_at)}
                  </p>
                </Link>
              ))}
            </div>
          </div>
        </aside>
      </div>

      {shareOpen && <ShareModal news={news} onClose={() => setShareOpen(false)} />}
    </div>
  )
}
