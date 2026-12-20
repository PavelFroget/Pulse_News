import { useState } from 'react'
import { Close, Search, Sliders } from './Icons'

export default function FilterBar({ catalogs, filters, onChange, onReset, total }) {
  const [open, setOpen] = useState(false)
  const [activePanel, setActivePanel] = useState(null) // 'tags' | 'regions' | 'date' | 'languages' | 'sources'

  const activeCount = [
    'category_id',
    'tag_id',
    'region_id',
    'language_code',
    'source_id',

    'query',
  ].filter((key) => filters[key]).length + Number(Boolean(filters.date_from || filters.date_to))

  const set = (key, value) => {
    onChange({ ...filters, [key]: value || undefined })
  }

  const setMultiple = (patches) => {
    onChange({ ...filters, ...patches })
  }

  const handleDatePreset = (preset) => {
    if (!preset || preset === 'all') {
      setMultiple({ date_preset: undefined, date_from: undefined, date_to: undefined })
      return
    }
    const now = new Date()
    let fromDate
    if (preset === 'today') {
      fromDate = new Date(now.getFullYear(), now.getMonth(), now.getDate()).toISOString()
    } else if (preset === '24h') {
      fromDate = new Date(Date.now() - 24 * 3600 * 1000).toISOString()
    } else if (preset === '7d') {
      fromDate = new Date(Date.now() - 7 * 24 * 3600 * 1000).toISOString()
    } else if (preset === '30d') {
      fromDate = new Date(Date.now() - 30 * 24 * 3600 * 1000).toISOString()
    }
    setMultiple({ date_preset: preset, date_from: fromDate, date_to: undefined })
  }

  const togglePanel = (panelName) => {
    setActivePanel((prev) => (prev === panelName ? null : panelName))
    setOpen(true)
  }

  return (
    <div className="terminal">
      {/* Terminal head */}
      <div className="terminal-head flex-wrap gap-2">
        <div className="flex items-center gap-2.5">
          <Sliders className="h-4 w-4 text-acid" />
          <div>
            <p className="font-mono text-xs font-bold uppercase tracking-[0.14em] text-ink">
              Фильтры ленты
            </p>
            <p className="font-mono text-[10px] text-dim">
              {total !== undefined
                ? `найдено ${total.toLocaleString('ru-RU')} материалов`
                : 'настройте сигнал выдачи'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 ml-auto">
          <span className={`badge ${activeCount > 0 ? 'badge-brand' : 'badge-slate'}`} aria-hidden="true">
            active:{activeCount}
          </span>
          {activeCount > 0 && (
            <button type="button" onClick={onReset} className="btn-danger btn-sm">
              <Close className="h-3.5 w-3.5" /> Сбросить ({activeCount})
            </button>
          )}
          <button
            type="button"
            onClick={() => setOpen((value) => !value)}
            className="btn-secondary btn-sm"
          >
            {open ? 'Свернуть' : 'Развернуть'}
          </button>
        </div>
      </div>

      {/* Horizontal Bar with Quick Buttons matching Wireframe Page 1:
          [ + ТЕГИ ] [ + РЕГИОНУ ] [ + ДАТА ] [ + ЯЗЫКУ ] [ + ИСТОЧНИК ] [ ПОИСК ] */}
      <div className="flex flex-wrap items-center gap-2 border-b border-line bg-panel2/60 px-4 py-2.5">
        <button
          type="button"
          onClick={() => togglePanel('tags')}
          className={`btn-sm border font-mono transition ${
            activePanel === 'tags' || filters.tag_id
              ? 'border-acid bg-acid text-black font-bold'
              : 'border-line2 bg-panel text-fog hover:border-acid hover:text-acid'
          }`}
        >
          + ТЕГИ {filters.tag_id ? '✓' : ''}
        </button>

        <button
          type="button"
          onClick={() => togglePanel('regions')}
          className={`btn-sm border font-mono transition ${
            activePanel === 'regions' || filters.region_id
              ? 'border-acid bg-acid text-black font-bold'
              : 'border-line2 bg-panel text-fog hover:border-acid hover:text-acid'
          }`}
        >
          + РЕГИОНУ {filters.region_id ? '✓' : ''}
        </button>

        <button
          type="button"
          onClick={() => togglePanel('date')}
          className={`btn-sm border font-mono transition ${
            activePanel === 'date' || filters.date_preset || filters.date_from || filters.date_to
              ? 'border-acid bg-acid text-black font-bold'
              : 'border-line2 bg-panel text-fog hover:border-acid hover:text-acid'
          }`}
        >
          + ДАТА {filters.date_preset || filters.date_from || filters.date_to ? '✓' : ''}
        </button>

        <button
          type="button"
          onClick={() => togglePanel('languages')}
          className={`btn-sm border font-mono transition ${
            activePanel === 'languages' || filters.language_code
              ? 'border-acid bg-acid text-black font-bold'
              : 'border-line2 bg-panel text-fog hover:border-acid hover:text-acid'
          }`}
        >
          + ЯЗЫКУ {filters.language_code ? '✓' : ''}
        </button>

        <button
          type="button"
          onClick={() => togglePanel('sources')}
          className={`btn-sm border font-mono transition ${
            activePanel === 'sources' || filters.source_id
              ? 'border-acid bg-acid text-black font-bold'
              : 'border-line2 bg-panel text-fog hover:border-acid hover:text-acid'
          }`}
        >
          + ИСТОЧНИК {filters.source_id ? '✓' : ''}
        </button>

        {/* Inline Search in Filter Bar (Page 1 Wireframe) */}
        <div className="relative ml-auto flex-1 sm:max-w-sm lg:max-w-md xl:max-w-lg min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-acid/80" />
          <input
            type="text"
            value={filters.query || ''}
            onChange={(e) => set('query', e.target.value)}
            placeholder="поиск по тексту статьи…"
            className="input h-9 pl-9 pr-7 text-xs"
            aria-label="Фильтр по ключевым словам"
          />
          {filters.query && (
            <button
              type="button"
              onClick={() => set('query', '')}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-dim hover:text-acid"
              title="Очистить поиск"
            >
              ✕
            </button>
          )}
        </div>
      </div>

      {/* Main Selects Grid (collapsible) */}
      <div className={`${open ? 'block' : 'hidden'} border-b border-line p-4`}>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <label className="block min-w-0">
            <span className="label">Категория</span>
            <select className="select h-9 text-xs" value={filters.category_id || ''}
              onChange={(e) => set('category_id', e.target.value)}>
              <option value="">Все категории</option>
              {catalogs.categories.map((category) => (
                <option key={category.id} value={category.id}>{category.name}</option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="label">Тег</span>
            <select
              className="select h-9 text-xs"
              value={filters.tag_id || ''}
              onChange={(e) => set('tag_id', e.target.value)}
            >
              <option value="">Все теги</option>
              {catalogs.tags.map((t) => (
                <option key={t.id} value={t.id}>
                  #{t.name}
                </option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="label">Регион</span>
            <select
              className="select h-9 text-xs"
              value={filters.region_id || ''}
              onChange={(e) => set('region_id', e.target.value)}
            >
              <option value="">Все регионы</option>
              {catalogs.regions.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="label">Язык</span>
            <select
              className="select h-9 text-xs"
              value={filters.language_code || ''}
              onChange={(e) => set('language_code', e.target.value)}
            >
              <option value="">Все языки</option>
              {catalogs.languages.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.name}
                </option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="label">Источник</span>
            <select
              className="select h-9 text-xs"
              value={filters.source_id || ''}
              onChange={(e) => set('source_id', e.target.value)}
            >
              <option value="">Все источники</option>
              {catalogs.sources.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.type})
                </option>
              ))}
            </select>
          </label>
        </div>

        {/* Date presets panel */}
          <div className="mt-3 border-t border-line2/60 pt-3">
            <span className="label mb-2">Период публикации</span>
            <div className="flex flex-wrap items-center gap-1.5">
              {[
                { id: 'all', label: 'За всё время' },
                { id: '24h', label: 'За 24 часа' },
                { id: 'today', label: 'Сегодня' },
                { id: '7d', label: 'За 7 дней' },
                { id: '30d', label: 'За 30 дней' },
              ].map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => handleDatePreset(p.id)}
                  className={`chip text-[11px] ${
                    (filters.date_preset || (filters.date_from || filters.date_to ? 'custom' : 'all')) === p.id ? 'chip-active' : ''
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <label className="min-w-0">
                <span className="label">Дата с</span>
                <input type="date" className="input" value={filters.date_preset ? '' : filters.date_from?.slice(0, 10) || ''}
                  max={filters.date_to?.slice(0, 10)}
                  onChange={(e) => setMultiple({ date_preset: undefined, date_from: e.target.value || undefined })} />
              </label>
              <label className="min-w-0">
                <span className="label">Дата по</span>
                <input type="date" className="input" value={filters.date_to?.slice(0, 10) || ''}
                  min={filters.date_preset ? undefined : filters.date_from?.slice(0, 10)}
                  onChange={(e) => setMultiple({ date_preset: undefined, date_from: filters.date_preset ? undefined : filters.date_from,
                    date_to: e.target.value ? e.target.value + 'T23:59:59.999999' : undefined })} />
              </label>
            </div>
          </div>
      </div>

      {/* Active Filters Row (styled as tags for all filters) */}
      {activeCount > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 px-4 py-2.5 bg-panel2/40">
          <span className="tech mr-1">активные:</span>
          {filters.category_id && (
            <button type="button" className="chip chip-active text-[11px]" title="Убрать категорию"
              onClick={() => set('category_id', undefined)}>
              категория: {catalogs.categories.find((c) => String(c.id) === String(filters.category_id))?.name || filters.category_id} ✕
            </button>
          )}
          {filters.tag_id && (
            <span className="chip chip-active inline-flex items-center gap-1.5 text-[11px]">
              #{catalogs.tags.find((t) => String(t.id) === String(filters.tag_id))?.name || 'тег'}
              <button
                type="button"
                onClick={() => set('tag_id', undefined)}
                className="hover:text-danger ml-0.5 text-xs font-bold"
                title="Убрать тег"
              >
                ✕
              </button>
            </span>
          )}
          {filters.region_id && (
            <span className="chip chip-active inline-flex items-center gap-1.5 text-[11px]">
              регион: {catalogs.regions.find((r) => String(r.id) === String(filters.region_id))?.name || filters.region_id}
              <button
                type="button"
                onClick={() => set('region_id', undefined)}
                className="hover:text-danger ml-0.5 text-xs font-bold"
                title="Убрать регион"
              >
                ✕
              </button>
            </span>
          )}
          {filters.language_code && (
            <span className="chip chip-active inline-flex items-center gap-1.5 text-[11px]">
              язык: {catalogs.languages.find((l) => l.code === filters.language_code)?.name || filters.language_code.toUpperCase()}
              <button
                type="button"
                onClick={() => set('language_code', undefined)}
                className="hover:text-danger ml-0.5 text-xs font-bold"
                title="Убрать язык"
              >
                ✕
              </button>
            </span>
          )}
          {filters.source_id && (
            <span className="chip chip-active inline-flex items-center gap-1.5 text-[11px]">
              источник: {catalogs.sources.find((s) => String(s.id) === String(filters.source_id))?.name || filters.source_id}
              <button
                type="button"
                onClick={() => set('source_id', undefined)}
                className="hover:text-danger ml-0.5 text-xs font-bold"
                title="Убрать источник"
              >
                ✕
              </button>
            </span>
          )}
          {(filters.date_preset || filters.date_from || filters.date_to) && (
            <span className="chip chip-active inline-flex items-center gap-1.5 text-[11px]">
              период: {filters.date_preset ? { '24h': '24ч', 'today': 'сегодня', '7d': '7 дней', '30d': '30 дней' }[filters.date_preset] || filters.date_preset : [filters.date_from?.slice(0, 10), filters.date_to?.slice(0, 10)].filter(Boolean).join(' — ')}
              <button
                type="button"
                onClick={() => handleDatePreset('all')}
                className="hover:text-danger ml-0.5 text-xs font-bold"
                title="Сбросить период"
              >
                ✕
              </button>
            </span>
          )}
          {filters.query && (
            <span className="chip chip-active inline-flex items-center gap-1.5 text-[11px]">
              поиск: «{filters.query}»
              <button
                type="button"
                onClick={() => set('query', '')}
                className="hover:text-danger ml-0.5 text-xs font-bold"
                title="Очистить поиск"
              >
                ✕
              </button>
            </span>
          )}
        </div>
      )}
    </div>
  )
}
