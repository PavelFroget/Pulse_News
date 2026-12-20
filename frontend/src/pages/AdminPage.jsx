import { useEffect, useRef, useState } from 'react'
import './AdminPage.css'
import PageHeader from '../components/PageHeader'
import {
  Chart,
  Check,
  Pause,
  Play,
  Plus,
  Refresh,
  Shield,
  Sliders,
  Trash,
  UserIcon,
} from '../components/Icons'
import { api, formatDate } from '../lib/api'
import { announceNewsChange } from '../lib/liveSync'

const roleLabels = { user: 'Пользователь', premium: 'Premium', admin: 'Администратор' }

export default function AdminPage() {
  const [tab, setTab] = useState('sources') // 'filters' | 'sources' | 'users' | 'system'
  const [stats, setStats] = useState(null)
  const [sources, setSources] = useState([])
  const [users, setUsers] = useState([])
  const [health, setHealth] = useState([])
  const [tags, setTags] = useState([])
  const [parseRun, setParseRun] = useState(null)

  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const tagSubmittingRef = useRef(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  // Form states
  const [sourceForm, setSourceForm] = useState({
    name: '',
    url: '',
    type: 'web',
    parse_frequency: 60,
    legal_consent_flag: true,
  })

  const [tagForm, setTagForm] = useState({
    name: '',
    slug: '',
    is_system: false,
  })

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const [statsData, sourcesData, usersData, healthData, tagsData] = await Promise.all([
        api('/admin/stats'),
        api('/sources'),
        api('/admin/users'),
        api('/admin/sources/health'),
        api('/tags'),
      ])
      setStats(statsData)
      setSources(sourcesData)
      setUsers(usersData)
      setHealth(healthData)
      setTags(tagsData)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  // Source mutations do not touch users or tags; refreshing only the affected
  // endpoints keeps the page responsive and avoids burning the per-user API quota.
  const loadSourceData = async () => {
    try {
      const [statsData, sourcesData, healthData] = await Promise.all([
        api('/admin/stats'),
        api('/sources'),
        api('/admin/sources/health'),
      ])
      setStats(statsData)
      setSources(sourcesData)
      setHealth(healthData)
    } catch (err) {
      setError(err.message)
    }
  }

  useEffect(() => {
    load()
    let cancelled = false
    api('/admin/parse/status')
      .then((data) => {
        if (!cancelled && data) setParseRun(data)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [])

  const notify = (text) => {
    setMessage(text)
    setError('')
    setTimeout(() => setMessage(''), 4000)
  }

  const reportParseFinished = (data) => {
    if (!data) return
    if (data.status === 'failed') {
      setError(data.error || 'Парсинг завершён с ошибкой')
      return
    }
    const summary = `Парсинг завершён: обработано ${data.processed_sources || 0} из ${data.total_sources || 0}, новых материалов ${data.created || 0}, ошибок ${data.errors || 0}`
    notify(data.message ? `${data.message}. ${summary}` : summary)
    if ((data.created || 0) > 0) announceNewsChange()
  }

  // Advance the persisted run one source per request so progress survives
  // serverless instance suspension between calls, and keep the button locked.
  useEffect(() => {
    if (!parseRun?.running) return undefined
    let cancelled = false
    let finished = false
    let timer
    const step = async () => {
      if (cancelled || finished) return
      try {
        const data = await api('/admin/parse/step', { method: 'POST' })
        if (cancelled) return
        setParseRun(data)
        if (!data.running) {
          finished = true
          reportParseFinished(data)
          await load()
          return
        }
      } catch {
        // Keep advancing through a transient network error.
      }
      if (!cancelled && !finished) {
        timer = setTimeout(step, 500)
      }
    }
    step()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [parseRun?.running, parseRun?.id])

  // Tags CRUD
  const addTag = async (e) => {
    e.preventDefault()
    if (tagSubmittingRef.current) return
    tagSubmittingRef.current = true
    setBusy('add-tag')
    setError('')
    try {
      const slug = tagForm.slug.trim() || tagForm.name.trim().toLowerCase().replace(/\s+/g, '-')
      await api('/tags', {
        method: 'POST',
        body: { name: tagForm.name.trim(), slug, is_system: tagForm.is_system },
        idempotency: true,
      })
      setTagForm({ name: '', slug: '', is_system: false })
      notify('Тег успешно создан')
      const updated = await api('/tags')
      setTags(updated)
    } catch (err) {
      setError(err.message)
    } finally {
      tagSubmittingRef.current = false
      setBusy('')
    }
  }

  const removeTag = async (t) => {
    if (!window.confirm(`Удалить тег #${t.name}?`)) return
    setBusy(`delete-tag-${t.id}`)
    try {
      await api(`/tags/${t.id}`, { method: 'DELETE' })
      notify(`Тег #${t.name} удален`)
      setTags((prev) => prev.filter((item) => item.id !== t.id))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy('')
    }
  }

  // Sources CRUD
  const addSource = async (event) => {
    event.preventDefault()
    setBusy('add-source')
    setError('')
    try {
      await api('/sources', {
        method: 'POST',
        body: { ...sourceForm, parse_frequency: Number(sourceForm.parse_frequency) },
      })
      setSourceForm({ name: '', url: '', type: 'web', parse_frequency: 60, legal_consent_flag: true })
      notify('Источник добавлен')
      await loadSourceData()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy('')
    }
  }

  const toggleSource = async (source) => {
    setBusy(`source-${source.id}`)
    try {
      await api(`/sources/${source.id}`, {
        method: 'PUT',
        body: { status: source.status === 'active' ? 'paused' : 'active' },
      })
      notify(source.status === 'active' ? 'Источник поставлен на паузу' : 'Источник активирован')
      await loadSourceData()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy('')
    }
  }

  const parseSource = async (source) => {
    if (busy === `parse-${source.id}`) return
    setBusy(`parse-${source.id}`)
    setError('')
    try {
      const result = await api(`/sources/${source.id}/parse`, { method: 'POST' })
      if (result.error) notify(`Ошибка «${source.name}»: ${result.error}`)
      else if (result.skipped) notify(`${source.name}: ${result.reason || 'пропущен'}`)
      else notify(`${source.name}: получено ${result.fetched}, новых ${result.created}`)
      if (result.created > 0) announceNewsChange()
      await loadSourceData()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy('')
    }
  }

  const parseAll = async () => {
    if (busy === 'parse-all' || parseRun?.running) return
    setBusy('parse-all')
    setError('')
    try {
      const result = await api('/admin/parse', { method: 'POST' })
      const run = result?.run || result
      setParseRun(run)
      if (run?.already_running) {
        notify('Парсинг уже выполняется — показываю прогресс')
      } else if (run?.running) {
        notify('Парсинг запущен')
      } else {
        reportParseFinished(run)
        await load()
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy('')
    }
  }

  const removeSource = async (source) => {
    if (busy === `delete-${source.id}`) return
    if (!window.confirm(`Удалить источник «${source.name}»? Все связанные с ним материалы также будут удалены.`)) return
    setBusy(`delete-${source.id}`)
    setError('')
    try {
      await api(`/sources/${source.id}?cascade=true`, { method: 'DELETE' })
      setSources((prev) => prev.filter((item) => item.id !== source.id))
      setHealth((prev) => prev.filter((item) => item.id !== source.id))
      notify(`Источник «${source.name}» и его материалы успешно удалены`)
      announceNewsChange()
      await loadSourceData()
    } catch (err) {
      if (err.status === 404) {
        setSources((prev) => prev.filter((item) => item.id !== source.id))
        setHealth((prev) => prev.filter((item) => item.id !== source.id))
        notify(`Источник «${source.name}» уже удалён`)
        await loadSourceData()
      } else {
        setError(err.message)
      }
    } finally {
      setBusy('')
    }
  }

  // Users update
  const updateUser = async (user, patch) => {
    setBusy(`user-${user.id}`)
    try {
      await api(`/admin/users/${user.id}`, { method: 'PUT', body: patch })
      notify('Пользователь обновлён')
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy('')
    }
  }

  const statCards = stats
    ? [
        { label: 'Новостей', value: stats.news_total, hint: `+${stats.news_published_today} за сегодня` },
        { label: 'Источников', value: stats.sources_total, hint: `${stats.sources_active} активных` },
        { label: 'Пользователей', value: stats.users_total, hint: 'все роли' },
        { label: 'Просмотров', value: stats.views_total, hint: 'всего' },
        { label: 'Тегов', value: stats.tags_total, hint: 'активных' },
        { label: 'Закладок', value: stats.bookmarks_total, hint: 'сохранено' },
      ]
    : []
  const parseRunning = Boolean(parseRun?.running)
  const parseStarting = busy === 'parse-all'
  const parseProgress = parseRun?.total_sources
    ? Math.min(100, Math.round(((parseRun.processed_sources || 0) / parseRun.total_sources) * 100))
    : 0

  return (
    <div className="container-page admin-page py-8">
      <PageHeader
        eyebrow="Служебный раздел"
        title="Панель управления"
        description=""
        actions={
          <button
            type="button"
            onClick={parseAll}
            disabled={parseRunning || parseStarting}
            className={`btn-primary ${parseRunning || parseStarting ? 'opacity-80' : ''}`}
            title={parseRunning ? 'Парсинг выполняется, дождитесь завершения' : 'Запустить парсинг всех активных источников'}
          >
            <Refresh className={`h-4 w-4 ${parseRunning || parseStarting ? 'animate-spin' : ''}`} />
            {parseRunning
              ? `Парсинг… ${parseRun.processed_sources || 0}/${parseRun.total_sources || 0}`
              : parseStarting ? 'Запускаем…' : 'Запустить парсинг'}
          </button>
        }
      />

      {message && (
        <div className="mt-4 flex items-center gap-2 border border-acid/50 bg-brand-50 px-4 py-3 font-mono text-base text-slate-600">
          <Check className="h-4 w-4 shrink-0 text-acid" /> <span className="font-bold text-acid">OK://</span> {message}
        </div>
      )}
      {error && (
        <div className="mt-4 border border-danger/60 bg-rose-50 px-4 py-3 font-mono text-base text-danger">
          <span className="font-bold">ERR://</span> {error}
        </div>
      )}
      {parseRunning && (
        <div className="mt-4 border border-acid/50 bg-brand-50 px-4 py-3 font-mono text-base text-slate-600">
          <div className="flex flex-wrap items-center gap-2">
            <Refresh className="h-4 w-4 animate-spin text-acid" />
            <span className="font-bold text-acid">PARSE://</span>
            <span>
              Идёт парсинг: {parseRun.processed_sources || 0}/{parseRun.total_sources || 0} источников
              {parseRun.current_source ? ` · сейчас: ${parseRun.current_source}` : ''}
            </span>
          </div>
          <div className="mt-2 h-1.5 w-full overflow-hidden bg-white/70">
            <div className="h-full bg-acid transition-all" style={{ width: `${parseProgress}%` }} />
          </div>
          <div className="mt-1 text-sm text-dim">
            новых материалов: {parseRun.created || 0} · дублей: {parseRun.duplicates || 0} · ошибок: {parseRun.errors || 0}
          </div>
        </div>
      )}
      {!parseRunning && parseRun?.id && (
        <div className="mt-4 border border-line2 bg-panel px-4 py-2.5 font-mono text-sm text-fog">
          Последний парсинг: {parseRun.status === 'failed' ? 'ошибка' : 'завершён'}
          {parseRun.started_at ? ` ${formatDate(parseRun.started_at)}` : ''} · источников{' '}
          {parseRun.processed_sources || 0}/{parseRun.total_sources || 0} · новых {parseRun.created || 0} · ошибок{' '}
          {parseRun.errors || 0}
        </div>
      )}

      {/* KPI Stats Grid */}
      <div className="mt-6 grid gap-3 sm:grid-cols-2 md:grid-cols-3 2xl:grid-cols-6">
        {statCards.map((card, index) => (
          <div key={card.label} className="stat-card">
            <span className="tech absolute right-2 top-2" aria-hidden="true">0{index + 1}</span>
            <span className="stat-value">{Number(card.value).toLocaleString('ru-RU')}</span>
            <span className="stat-label">{card.label}</span>
            <span className="tech normal-case tracking-normal">{card.hint}</span>
          </div>
        ))}
      </div>

      {/* Main Tabs matching Wireframe Page 8:
          [ ТЕГИ ] [ ИСТОЧНИКИ ] [ ПОЛЬЗОВАТЕЛИ ] [ СОСТОЯНИЕ СИСТЕМЫ ] */}
      <div className="mt-6 flex flex-wrap gap-1.5 border border-line2 p-1 bg-panel">
        {[
          { id: 'filters', label: 'ТЕГИ', icon: Sliders },
          { id: 'sources', label: 'ИСТОЧНИКИ', icon: Refresh },
          { id: 'users', label: 'ПОЛЬЗОВАТЕЛИ', icon: UserIcon },
          { id: 'system', label: 'СОСТОЯНИЕ СИСТЕМЫ', icon: Chart },
        ].map((item) => {
          const Icon = item.icon
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`inline-flex flex-auto items-center justify-center gap-2 border px-4 py-2.5 font-mono text-base font-semibold uppercase tracking-normal transition ${
                tab === item.id
                  ? 'border-acid bg-acid text-black font-bold'
                  : 'border-transparent text-fog hover:border-line2 hover:bg-panel2 hover:text-acid'
              }`}
            >
              <Icon className="h-4 w-4" /> {item.label}
            </button>
          )
        })}
      </div>

      {/* ================= TAB CONTENT ================= */}
      <div className="mt-5">
        {loading ? (
          <div className="skeleton h-72" />
        ) : tab === 'filters' ? (
          /* TAB: ТЕГИ */
          <div className="space-y-6">
            {/* Tags Management */}
            <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
              <div className="card p-5">
                <div className="terminal-head mb-4 -mx-5 -mt-5">
                  <span className="terminal-title">taxonomy://tags ({tags.length})</span>
                </div>
                <div className="flex flex-wrap gap-2 max-h-72 overflow-y-auto pr-2">
                  {tags.map((t) => (
                    <span
                      key={t.id}
                      className="inline-flex items-center gap-1.5 border border-line2 bg-panel2 px-2.5 py-1 font-mono text-base text-fog"
                    >
                      #{t.name}
                      <button
                        type="button"
                        onClick={() => removeTag(t)}
                        disabled={busy === `delete-tag-${t.id}`}
                        className="text-dim hover:text-danger ml-1"
                        title="Удалить тег"
                      >
                        ✕
                      </button>
                    </span>
                  ))}
                </div>
              </div>

              {/* Add Tag Form */}
              <form onSubmit={addTag} className="terminal h-fit">
                <div className="terminal-head">
                  <span className="flex items-center gap-2">
                    <Plus className="h-4 w-4 text-acid" />
                    <span className="terminal-title">add://tag</span>
                  </span>
                </div>
                <div className="space-y-3 p-5">
                  <label className="block">
                    <span className="label">Название тега</span>
                    <input
                      required
                      value={tagForm.name}
                      onChange={(e) => setTagForm({ ...tagForm, name: e.target.value })}
                      className="input"
                      placeholder="Например, Криптовалюта"
                    />
                  </label>
                  <label className="block">
                    <span className="label">Slug</span>
                    <input
                      value={tagForm.slug}
                      onChange={(e) => setTagForm({ ...tagForm, slug: e.target.value })}
                      className="input"
                      placeholder="crypto (необязательно)"
                    />
                  </label>
                  <button
                    type="submit"
                    disabled={busy === 'add-tag'}
                    className="btn-primary w-full mt-2"
                  >
                    {busy === 'add-tag' ? 'Создаем…' : 'Создать тег'}
                  </button>
                </div>
              </form>
            </div>
          </div>
        ) : tab === 'sources' ? (
          /* TAB: ИСТОЧНИКИ */
          <div className="grid gap-5 xl:grid-cols-[1fr_360px]">
            <div className="table-wrap">
              <table className="table-base">
                <thead>
                  <tr>
                    <th>Источник</th>
                    <th>Тип</th>
                    <th>Частота</th>
                    <th>Статус</th>
                    <th>Последний парсинг</th>
                    <th className="text-right">Действия</th>
                  </tr>
                </thead>
                <tbody>
                  {sources.map((source) => {
                    const healthRow = health.find((item) => item.id === source.id)
                    return (
                      <tr key={source.id}>
                        <td data-label="Источник">
                          <div className="font-semibold text-slate-600">{source.name}</div>
                          <div className="font-mono text-base text-dim">{source.url}</div>
                        </td>
                        <td data-label="Тип"><span className="badge-slate uppercase">{source.type}</span></td>
                        <td data-label="Частота" className="text-base text-fog">{source.parse_frequency} мин</td>
                        <td data-label="Статус">
                          <span className={source.status === 'active' ? 'badge-accent' : source.status === 'error' ? 'badge-amber' : 'badge-slate'}>
                            {source.status}
                          </span>
                          {healthRow?.is_stale && <span className="ml-1 font-mono text-base text-warn">устарел</span>}
                        </td>
                        <td data-label="Последний парсинг" className="text-base text-fog">
                          {source.last_parsed_at ? formatDate(source.last_parsed_at) : '—'}
                        </td>
                        <td data-label="Действия">
                          <div className="flex flex-wrap items-center justify-end gap-1">
                            <button
                              type="button"
                              onClick={() => parseSource(source)}
                              disabled={busy === `parse-${source.id}`}
                              className="border border-line2 p-2 text-dim transition hover:border-acid hover:text-acid disabled:opacity-50"
                              title="Запустить парсинг"
                            >
                              <Refresh className={`h-4 w-4 ${busy === `parse-${source.id}` ? 'animate-spin' : ''}`} />
                            </button>
                            <button
                              type="button"
                              onClick={() => toggleSource(source)}
                              disabled={busy === `source-${source.id}`}
                              className="border border-line2 p-2 text-dim transition hover:border-acid hover:text-acid disabled:opacity-50"
                              title={source.status === 'active' ? 'Пауза' : 'Активировать'}
                            >
                              {source.status === 'active' ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
                            </button>
                            <button
                              type="button"
                              onClick={() => removeSource(source)}
                              disabled={busy === `delete-${source.id}`}
                              className="border border-line2 p-2 text-dim transition hover:border-danger hover:text-danger disabled:opacity-50"
                              title={busy === `delete-${source.id}` ? 'Удаляем…' : 'Удалить'}
                            >
                              <Trash className={`h-4 w-4 ${busy === `delete-${source.id}` ? 'animate-pulse' : ''}`} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>

            <form onSubmit={addSource} className="terminal h-fit">
              <div className="terminal-head">
                <span className="flex items-center gap-2">
                  <Plus className="h-4 w-4 text-acid" />
                  <span className="terminal-title">add://source</span>
                </span>
              </div>
              <div className="space-y-3 p-5">
                <label className="block">
                  <span className="label">Название</span>
                  <input required value={sourceForm.name} onChange={(event) => setSourceForm({ ...sourceForm, name: event.target.value })} className="input" placeholder="Например, Lenta.ru" />
                </label>
                <label className="block">
                  <span className="label">URL</span>
                  <input required type="url" value={sourceForm.url} onChange={(event) => setSourceForm({ ...sourceForm, url: event.target.value })} className="input" placeholder="https://example.com/rss" />
                </label>
                <div className="grid sm:grid-cols-2 gap-3">
                  <label className="block">
                    <span className="label">Тип</span>
                    <select value={sourceForm.type} onChange={(event) => setSourceForm({ ...sourceForm, type: event.target.value })} className="select">
                      <option value="web">Web/RSS</option>
                      <option value="telegram">Telegram</option>
                    </select>
                  </label>
                  <label className="block">
                    <span className="label">Период, мин</span>
                    <input type="number" min="5" value={sourceForm.parse_frequency} onChange={(event) => setSourceForm({ ...sourceForm, parse_frequency: event.target.value })} className="input" />
                  </label>
                </div>
                <label className="flex items-start gap-2.5 font-mono text-base leading-5 text-fog">
                  <input
                    type="checkbox"
                    checked={sourceForm.legal_consent_flag}
                    onChange={(event) => setSourceForm({ ...sourceForm, legal_consent_flag: event.target.checked })}
                  />
                  Юридическое согласие на сбор материалов получено
                </label>
                <button type="submit" disabled={busy === 'add-source'} className="btn-primary w-full">
                  {busy === 'add-source' ? 'Добавляем…' : 'Добавить источник'}
                </button>
              </div>
            </form>
          </div>
        ) : tab === 'users' ? (
          /* TAB: ПОЛЬЗОВАТЕЛИ */
          <div className="table-wrap">
            <table className="table-base">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Email</th>
                  <th>Роль</th>
                  <th>Статус</th>
                  <th>Регистрация</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id}>
                    <td data-label="ID" className="font-mono text-base text-dim">#{u.id}</td>
                    <td data-label="Email">
                      <div className="font-semibold text-slate-600">{u.email}</div>
                    </td>
                    <td data-label="Роль">
                      <select
                        value={u.role?.name || 'user'}
                        onChange={(event) => updateUser(u, { role: event.target.value })}
                        disabled={busy === `user-${u.id}`}
                        className="select"
                      >
                        {Object.entries(roleLabels).map(([value, label]) => (
                          <option key={value} value={value}>{label}</option>
                        ))}
                      </select>
                    </td>
                    <td data-label="Статус">
                      <select
                        value={u.status}
                        onChange={(event) => updateUser(u, { status: event.target.value })}
                        disabled={busy === `user-${u.id}`}
                        className="select"
                      >
                        <option value="active">active</option>
                        <option value="inactive">inactive</option>
                        <option value="banned">banned</option>
                      </select>
                    </td>
                    <td data-label="Регистрация" className="text-base text-fog">{formatDate(u.created_at, false)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          /* TAB: СОСТОЯНИЕ СИСТЕМЫ */
          <div className="grid gap-4 md:grid-cols-2">
            <div className="card p-6">
              <div className="flex items-center gap-2.5">
                <Shield className="h-5 w-5 text-acid" />
                <div>
                  <p className="tech-acid">sys://parsers</p>
                  <h2 className="font-display text-xl font-bold uppercase tracking-tight text-ink">Парсеры</h2>
                </div>
              </div>
              <div className="mt-4 space-y-2">
                {health.map((item) => (
                  <div key={item.id} className="flex flex-wrap gap-3 items-center justify-between border border-line bg-panel2 px-3 py-2.5">
                    <span className="font-mono text-base font-semibold text-slate-600">{item.name}</span>
                    <span className="flex flex-wrap items-center gap-2">
                      <span className={item.status === 'active' ? 'badge-accent' : 'badge-slate'}>{item.status}</span>
                      {item.is_stale && <span className="badge-amber">нет данных</span>}
                    </span>
                  </div>
                ))}
              </div>
            </div>
            <div className="card p-6">
              <p className="tech-acid">sys://activity</p>
              <h2 className="mt-1.5 font-display text-xl font-bold uppercase tracking-tight text-ink">Последняя активность</h2>
              <p className="mt-3 font-mono text-lg leading-relaxed text-slate-600">
                Последний успешный парсинг: {stats?.last_parse_at ? formatDate(stats.last_parse_at) : 'ещё не запускался'}
              </p>
              <p className="mt-2 font-mono text-base leading-6 text-dim">
                <span className="text-acid" aria-hidden="true">&gt;</span> парсер работает по расписанию каждые 15 минут
                при включённом планировщике.
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
