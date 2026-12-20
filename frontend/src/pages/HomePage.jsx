import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import EmptyState from '../components/EmptyState'
import FilterBar from '../components/FilterBar'
import GlobePlanet from '../components/GlobePlanet'
import NewsCard from '../components/NewsCard'
import { ArrowRight, Pulse, Sparkles } from '../components/Icons'
import { useAuth } from '../context/AuthContext'
import { api } from '../lib/api'
import { subscribeLiveChanges } from '../lib/liveSync'
import { useAutoRefresh } from '../lib/useAutoRefresh'

const TABS = [
  { id: 'all', label: 'Все новости', sort: 'recent', icon: Pulse },
  { id: 'recommendations', label: 'Рекомендации', sort: 'recommendations', icon: Sparkles },
]

const emptyCatalogs = { categories: [], regions: [], languages: [], sources: [], tags: [] }

function readFilters(search) {
  const params = new URLSearchParams(search)
  return {
    query: params.get('q') || '',
    category_id: params.get('category_id') || undefined,
    tag_id: params.get('tag_id') || undefined,
    region_id: params.get('region_id') || undefined,
    language_code: params.get('language_code') || undefined,
    source_id: params.get('source_id') || undefined,
    date_from: params.get('date_from') || undefined,
    date_to: params.get('date_to') || undefined,
    date_preset: params.get('date_preset') || undefined,
  }
}

function buildNewsQuery(filters, pageNumber, sortBy) {
  const params = new URLSearchParams({
    page: String(pageNumber),
    limit: '13',
    sort_by: sortBy,
  })
  Object.entries(filters).forEach(([key, value]) => {
    if (value && key !== 'date_preset') params.set(key, value)
  })
  return params.toString()
}

function HeroMarquee() {
  const row = (
    <span className="flex shrink-0 items-center" aria-hidden="true">
      {['FEED://LIVE', 'НОВОСТИ БЕЗ ШУМА', 'GLITCH.RU', 'ПУЛЬС_ДНЯ', 'DITHERED://TRUTH'].map((item, index) => (
        <span key={index} className="flex items-center">
          <span className={index % 2 === 0 ? 'text-dim' : 'text-acid'}>{item}</span>
          <span className="mx-3 text-line2">//</span>
        </span>
      ))}
    </span>
  )
  return (
    <div className="marquee border-y border-line2 bg-panel">
      <div className="marquee-track marquee-fast py-1.5 font-mono text-[10px] uppercase tracking-[0.3em]">
        {row}
        {row}
      </div>
    </div>
  )
}

export default function HomePage() {
  const location = useLocation()
  const navigate = useNavigate()
  const { user } = useAuth()
  const [catalogs, setCatalogs] = useState(emptyCatalogs)
  const [filters, setFilters] = useState(() => readFilters(location.search))
  const [tab, setTab] = useState('all')
  const [sortBy, setSortBy] = useState('recent')
  const [page, setPage] = useState(1)
  const [reloadKey, setReloadKey] = useState(0)
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [totalPages, setTotalPages] = useState(1)
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [error, setError] = useState('')
  const liveStateRef = useRef({ filters, sortBy, page })
  const liveAbortRef = useRef(null)

  useEffect(() => {
    liveStateRef.current = { filters, sortBy, page }
  }, [filters, page, sortBy])

  useEffect(() => {
    setFilters((prev) => {
      const next = { ...prev, ...readFilters(location.search) }
      return JSON.stringify(next) === JSON.stringify(prev) ? prev : next
    })
    setPage(1)
  }, [location.search])

  useEffect(() => {
    let cancelled = false
    Promise.allSettled([
      api('/regions'),
      api('/languages'),
      api('/sources'),
      api('/tags'),
      api('/categories'),
    ]).then((results) => {
      if (cancelled) return
      const value = (index) => (results[index].status === 'fulfilled' ? results[index].value : [])
      setCatalogs({
        regions: value(0),
        languages: value(1),
        sources: value(2),
        tags: value(3),
        categories: value(4),
      })
    })
    return () => {
      cancelled = true
    }
  }, [])

  const filterKey = useMemo(() => JSON.stringify(filters), [filters])

  const refreshFeed = useCallback(() => {
    const snapshot = liveStateRef.current
    const snapshotFilterKey = JSON.stringify(snapshot.filters)
    liveAbortRef.current?.abort()
    const controller = new AbortController()
    liveAbortRef.current = controller
    api(`/news?${buildNewsQuery(snapshot.filters, 1, snapshot.sortBy)}`, { signal: controller.signal })
      .then((data) => {
        if (controller.signal.aborted) return
        const latest = liveStateRef.current
        if (latest.sortBy !== snapshot.sortBy || JSON.stringify(latest.filters) !== snapshotFilterKey) return
        setItems((prev) => {
          if (latest.page === 1) return data.items
          const freshById = new Map(data.items.map((item) => [item.id, item]))
          const existingIds = new Set(prev.map((item) => item.id))
          const added = data.items.filter((item) => !existingIds.has(item.id))
          const updated = prev.map((item) => freshById.get(item.id) || item)
          return [...added, ...updated]
        })
        setTotal(data.total)
        setTotalPages(data.total_pages)
      })
      .catch(() => {
        // Background refresh errors keep the current feed; the next tick retries.
      })
  }, [])

  useEffect(() => {
    liveAbortRef.current?.abort()
    const controller = new AbortController()

    if (page === 1) setLoading(true)
    else setLoadingMore(true)
    setError('')

    api(`/news?${buildNewsQuery(filters, page, sortBy)}`, { signal: controller.signal })
      .then((data) => {
        setItems((prev) => (page === 1 ? data.items : [...prev, ...data.items]))
        setTotal(data.total)
        setTotalPages(data.total_pages)
      })
      .catch((err) => {
        if (err.name !== 'AbortError') setError(err.message)
      })
      .finally(() => {
        setLoading(false)
        setLoadingMore(false)
      })

    return () => controller.abort()
  }, [filterKey, page, sortBy, reloadKey])

  useEffect(
    () =>
      subscribeLiveChanges((change) => {
        if (change.type === 'news') refreshFeed()
      }),
    [refreshFeed],
  )

  useAutoRefresh(refreshFeed)

  const updateFilters = useCallback((next) => {
    setFilters(next)
    setPage(1)
  }, [])

  const resetFilters = () => {
    setFilters({
      query: '',
      category_id: undefined,
      tag_id: undefined,
      region_id: undefined,
      language_code: undefined,
      source_id: undefined,
      date_from: undefined,
      date_to: undefined,
      date_preset: undefined,
    })
    setPage(1)
    navigate('/', { replace: true })
  }

  const activeTab = tab
  const hero = items[0]
  const rest = page === 1 ? items.slice(1) : items
  const personalFeed = activeTab === 'recommendations' && Boolean(user)

  const stats = [
    { value: total || '———', label: 'материалов' },
    { value: catalogs.tags.length || 15, label: 'тегов' },
    { value: catalogs.sources.length || 8, label: 'источников' },
  ]

  return (
    <div className="container-page py-6 sm:py-8">
      {/* ================= HERO (with Planet from Wireframes Page 1) ================= */}
      <section className="relative overflow-hidden border-2 border-line2 bg-panel">
        <div className="dither absolute inset-0 opacity-60" aria-hidden="true" />
        <span className="pixel absolute right-4 top-4 hidden text-[10px] text-acid/70 md:block" aria-hidden="true">
          REC ● LIVE
        </span>
        <span className="tech absolute bottom-4 right-4 hidden select-none md:block" aria-hidden="true">
          grid_48px /// rgb_offset_3px
        </span>

        <div className="relative px-6 py-10 sm:px-12 sm:py-16">
          {/* Central Interactive Planet (Page 1 Wireframe) */}
          <div className="mb-8 flex justify-center w-full">
            <GlobePlanet />
          </div>

          <div className="grid gap-12 lg:grid-cols-[1.6fr_1fr] xl:grid-cols-[1.75fr_1fr] lg:items-end">
            <div>
              <div className="flex flex-wrap items-center gap-3">
                <span className="index-mark">ПУЛЬС ДНЯ</span>
                <span className="tech">signal://strong ▓▓▓░</span>
              </div>

              <h1 className="mt-5 font-display font-bold uppercase leading-[0.88] tracking-tight text-ink">
                <span
                  className="glitch block text-[12vw] sm:text-7xl lg:text-[84px] xl:text-[94px]"
                  data-text="Новости без шума."
                >
                  Новости без шума.
                </span>
                <span className="text-outline mt-2 block text-[7.5vw] sm:text-5xl lg:text-[50px] xl:text-[56px]">
                  Только то, что важно вам
                </span>
              </h1>

              <p className="mt-6 max-w-2xl xl:max-w-3xl font-mono text-xs leading-7 text-fog sm:text-sm">
                <span className="text-acid" aria-hidden="true">&gt;&gt;</span>{' '}
                Собираем материалы из {catalogs.sources.length || 8} источников, убираем дубли и
                классифицируем по темам. Настройте интересы — и лента подстроится под вас.
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-4">
                <Link to={user ? '/profile' : '/auth'} className="btn-primary sm:px-6 sm:py-3.5 sm:text-sm">
                  {user ? 'Настроить интересы' : 'Создать аккаунт'}
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <a href="#feed" className="btn-secondary sm:px-6 sm:py-3.5 sm:text-sm">
                  Смотреть ленту <span aria-hidden="true">↓</span>
                </a>
              </div>
            </div>

            {/* terminal stats */}
            <div className="grid grid-cols-3 gap-px border border-line2 bg-line2 lg:grid-cols-1">
              <div className="terminal-head col-span-3 hidden bg-panel2 lg:col-span-1 lg:flex px-4 py-2.5">
                <span className="terminal-title">stats://realtime</span>
                <span className="tech" aria-hidden="true">····|····|····</span>
              </div>
              {stats.map((stat, index) => (
                <div key={stat.label} className="relative bg-canvas/95 p-5 lg:p-6">
                  <span className="tech absolute right-3 top-3" aria-hidden="true">0{index + 1}</span>
                  <div className="font-display text-3xl font-bold leading-none text-acid sm:text-4xl xl:text-5xl">
                    {stat.value}
                  </div>
                  <div className="tech mt-2.5 text-xs">{stat.label}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      <HeroMarquee />

      {/* ================= FEED ================= */}
      <section id="feed" className="mt-8">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="-mx-1 flex gap-2 overflow-x-auto pb-1">
            {TABS.map((feedTab) => {
              const Icon = feedTab.icon
              const active = activeTab === feedTab.id
              return (
                <button
                  key={feedTab.id}
                  type="button"
                  onClick={() => {
                    setTab(feedTab.id)
                    setSortBy(feedTab.sort)
                    setPage(1)
                  }}
                  className={`inline-flex shrink-0 items-center gap-2 border px-4 py-2.5 font-mono text-xs font-semibold uppercase tracking-[0.12em] transition ${
                    active
                      ? 'border-acid bg-acid text-black font-bold'
                      : 'border-line2 text-fog hover:border-acid hover:text-acid'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {feedTab.label}
                </button>
              )
            })}
          </div>
        </div>

        {activeTab === 'recommendations' && !user && (
          <div className="mt-4 flex flex-wrap items-center gap-3 border border-acid/50 bg-brand-50 px-4 py-3">
            <Sparkles className="h-5 w-5 shrink-0 text-acid" />
            <span className="flex-1 font-mono text-xs leading-5 text-slate-600">
              Для гостей новости отсортированы по дате публикации, сначала новые. Войдите для персональных рекомендаций.
            </span>
            <Link to="/auth" className="btn-primary btn-sm">Войти</Link>
          </div>
        )}

        <div className="mt-4">
          <FilterBar
            catalogs={catalogs}
            filters={filters}
            onChange={updateFilters}
            onReset={resetFilters}
            total={total}
          />
        </div>

        <div className="mt-6">
          {loading ? (
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              <div className="skeleton h-64 md:col-span-2 xl:col-span-3" />
              {[0, 1, 2, 3, 4, 5].map((index) => (
                <div key={index} className="skeleton h-56" />
              ))}
            </div>
          ) : error ? (
            <EmptyState
              title="Не удалось загрузить ленту"
              description={error}
              action={<button type="button" onClick={() => setReloadKey((value) => value + 1)} className="btn-primary">Повторить</button>}
            />
          ) : items.length === 0 ? (
            <EmptyState
              title={personalFeed ? 'Пока нет новостей по вашим любимым тегам' : 'По этим фильтрам ничего нет'}
              description={
                personalFeed
                  ? 'Перейдите в личный кабинет и отметьте интересующие темы, чтобы лента подобрала для вас новости.'
                  : 'Попробуйте изменить тег, дату или поисковый запрос.'
              }
              action={
                personalFeed ? (
                  <Link to="/profile" className="btn-primary">Выбрать любимые теги</Link>
                ) : (
                  <button type="button" onClick={resetFilters} className="btn-secondary">Сбросить фильтры</button>
                )
              }
            />
          ) : (
            <div className="space-y-4">
              {hero && page === 1 && <NewsCard news={hero} featured onChange={() => setPage(1)} />}
              <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                {rest.map((news) => (
                  <NewsCard key={news.id} news={news} onChange={() => setPage(1)} />
                ))}
              </div>
            </div>
          )}
        </div>

        {!loading && !error && page < totalPages && (
          <div className="mt-8 flex flex-col items-center gap-3">
            <button
              type="button"
              onClick={() => setPage((value) => value + 1)}
              disabled={loadingMore}
              className="btn-secondary min-w-[240px]"
            >
              {loadingMore ? 'Загружаем…' : 'Показать ещё новости'}
            </button>
            <span className="tech">
              показано {items.length} / {total.toLocaleString('ru-RU')} · buffer_
            </span>
          </div>
        )}
      </section>
    </div>
  )
}
