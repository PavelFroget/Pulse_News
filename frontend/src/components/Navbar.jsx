import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import {
  Bookmark,
  Chart,
  ChevronDown,
  Close,
  Logout,
  Menu,
  Pulse,
  Search,
  Shield,
  Sliders,
  Sparkles,
  TrendUp,
  UserIcon,
} from './Icons'

const roleLabels = {
  guest: 'Гость',
  user: 'Пользователь',
  premium: 'Premium',
  admin: 'Администратор',
}

const roleTags = {
  guest: 'GUEST',
  user: 'USR',
  premium: 'PRM',
  admin: 'ROOT',
}

const TICKER = [
  'PULSENEWS//FEED',
  'СИГНАЛ ПОЙМАН',
  'НОВОСТИ БЕЗ ШУМА',
  'DITHER://ON',
  'PARSERS:ACTIVE',
  'ЦИФРОВОЙ ПУЛЬС',
  'RGB_OFFSET:3PX',
  'AI-SUMMARY:READY',
  'SCANLINES:ON',
  'NO_LOGO_JUST_TYPE',
]

function Ticker() {
  const row = (
    <span className="flex shrink-0 items-center" aria-hidden="true">
      {TICKER.map((item, index) => (
        <span key={index} className="flex items-center">
          <span className={index % 2 === 0 ? 'text-acid' : 'text-dim'}>{item}</span>
          <span className="mx-4 text-line2">✕</span>
        </span>
      ))}
    </span>
  )
  return (
    <div className="marquee border-b border-line bg-panel">
      <div className="marquee-track py-1">
        {row}
        {row}
      </div>
    </div>
  )
}

function navClass({ isActive }) {
  return `nav-link ${isActive ? 'nav-link-active' : ''}`
}

export default function Navbar() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [query, setQuery] = useState('')
  const [menuOpen, setMenuOpen] = useState(false)
  const [profileOpen, setProfileOpen] = useState(false)
  const profileRef = useRef(null)

  const [avatar, setAvatar] = useState(() => {
    return user ? localStorage.getItem(`pn_avatar_${user.id}`) : null
  })

  useEffect(() => {
    const updateAvatar = () => {
      setAvatar(user ? localStorage.getItem(`pn_avatar_${user.id}`) : null)
    }
    updateAvatar()
    window.addEventListener('pn:avatar-updated', updateAvatar)
    return () => window.removeEventListener('pn:avatar-updated', updateAvatar)
  }, [user])

  useEffect(() => {
    setMenuOpen(false)
    setProfileOpen(false)
  }, [location.pathname])

  useEffect(() => {
    const onClick = (event) => {
      if (profileRef.current && !profileRef.current.contains(event.target)) setProfileOpen(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  useEffect(() => {
    const params = new URLSearchParams(location.search)
    setQuery(params.get('q') || '')
  }, [location.search])

  const submitSearch = (event) => {
    event.preventDefault()
    const value = query.trim()
    navigate(value ? `/?q=${encodeURIComponent(value)}` : '/')
  }

  const role = user?.role?.name || 'guest'

  return (
    <header className="sticky top-0 z-40 border-b border-line2 bg-canvas/95 backdrop-blur-sm">
      <Ticker />

      <div className="container-page flex h-16 items-center gap-2 sm:gap-3 xl:gap-4">
        <Link to="/" className="group flex shrink-0 items-center gap-2.5" aria-label="PulseNews — на главную">
          <span className="grid h-9 w-9 place-items-center border border-acid bg-acid text-black transition group-hover:animate-flicker">
            <Pulse className="h-5 w-5" strokeWidth={2.2} />
          </span>
          <span className="hidden sm:block">
            <span className="block font-display text-[19px] font-bold uppercase leading-5 tracking-tight text-ink">
              Pulse<span className="text-acid">//</span>News
            </span>
            <span className="tech block">агрегатор_новостей</span>
          </span>
        </Link>

        <form onSubmit={submitSearch} className="relative hidden min-w-0 flex-1 md:block lg:max-w-xs xl:max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-acid" />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="поиск по сигналу…"
            className="input h-10 pl-9 pr-14 text-xs"
            aria-label="Поиск по новостям"
          />
          <button
            type="submit"
            className="absolute right-1.5 top-1/2 -translate-y-1/2 border border-line2 bg-panel2 px-2 py-1 font-mono text-[10px] font-bold uppercase tracking-widest text-fog transition hover:border-acid hover:text-acid"
          >
            GO
          </button>
        </form>

        <nav className="ml-auto hidden shrink-0 items-center gap-1 lg:flex">
          <NavLink to="/" end className={navClass}>
            <span aria-hidden="true" className="text-acid/70">/</span>
            <span>Лента</span>
          </NavLink>
          <NavLink to="/premium" className={navClass}>
            <Sparkles className="h-3.5 w-3.5 shrink-0" />
            <span>Premium</span>
          </NavLink>
          {user && (
            <NavLink to="/bookmarks" className={navClass}>
              <span>Избранное</span>
            </NavLink>
          )}
          {user && (
            <NavLink to="/history" className={navClass}>
              <span>История</span>
            </NavLink>
          )}
          {role === 'admin' && (
            <NavLink to="/admin" className={navClass}>
              <Shield className="h-3.5 w-3.5 shrink-0" />
              <span>Админка</span>
            </NavLink>
          )}
        </nav>

        <div className="ml-auto flex shrink-0 items-center gap-2 lg:ml-2">
          {user ? (
            <div className="relative" ref={profileRef}>
              <button
                type="button"
                onClick={() => setProfileOpen((value) => !value)}
                className="flex h-10 items-center gap-2 border border-line2 bg-panel px-2.5 text-left transition hover:border-acid"
                aria-expanded={profileOpen}
              >
                {/* User Avatar preview in Navbar */}
                {avatar && (avatar.startsWith('data:image') || avatar.startsWith('http')) ? (
                  <img
                    src={avatar}
                    alt="Аватарка"
                    className="h-7 w-7 shrink-0 border border-acid/50 object-cover"
                  />
                ) : (
                  <span className="grid h-7 w-7 shrink-0 place-items-center border border-acid/50 bg-acid/10 text-acid font-bold text-xs">
                    {role === 'admin' ? <Shield className="h-3.5 w-3.5" /> : (user.email?.[0] || 'U').toUpperCase()}
                  </span>
                )}
                <span className="hidden min-w-0 max-w-[120px] sm:block xl:max-w-[150px]">
                  <span className="block truncate font-mono text-[11px] font-semibold leading-tight text-ink">{user.email}</span>
                  <span className="block truncate font-mono text-[9px] uppercase leading-tight tracking-[0.18em] text-dim">
                    [{roleTags[role] || role}] {roleLabels[role] || role}
                  </span>
                </span>
                <ChevronDown className="h-3.5 w-3.5 shrink-0 text-dim" />
              </button>

              {profileOpen && (
                <div className="absolute right-0 z-50 mt-2 w-64 border border-line2 bg-panel p-0 shadow-brut">
                  <div className="border-b border-line2 bg-panel2 px-3 py-2.5">
                    <p className="tech-acid">user://session</p>
                    <p className="mt-1 truncate font-mono text-xs font-semibold text-ink">{user.email}</p>
                    <p className="mt-0.5 font-mono text-[10px] text-fog">
                      {roleLabels[role] || role}
                    </p>
                  </div>
                  <div className="p-1.5">
                    <Link
                      to="/profile"
                      className="flex items-center gap-2 border border-transparent px-3 py-2 font-mono text-xs text-slate-600 transition hover:border-line2 hover:bg-panel2 hover:text-acid"
                    >
                      <Chart className="h-3.5 w-3.5 text-dim" /> Профиль и настройки
                    </Link>
                    <Link
                      to="/premium"
                      className="flex items-center gap-2 border border-transparent px-3 py-2 font-mono text-xs text-slate-600 transition hover:border-line2 hover:bg-panel2 hover:text-acid"
                    >
                      <Sparkles className="h-3.5 w-3.5 text-dim" /> Premium-подписка
                    </Link>
                    <Link
                      to="/bookmarks"
                      className="flex items-center gap-2 border border-transparent px-3 py-2 font-mono text-xs text-slate-600 transition hover:border-line2 hover:bg-panel2 hover:text-acid"
                    >
                      <Bookmark className="h-3.5 w-3.5 text-dim" /> Избранное
                    </Link>
                    <Link
                      to="/history"
                      className="flex items-center gap-2 border border-transparent px-3 py-2 font-mono text-xs text-slate-600 transition hover:border-line2 hover:bg-panel2 hover:text-acid"
                    >
                      <Chart className="h-3.5 w-3.5 text-dim" /> История чтения
                    </Link>
                    {role === 'admin' && (
                      <Link
                        to="/admin"
                        className="flex items-center gap-2 border border-transparent px-3 py-2 font-mono text-xs text-slate-600 transition hover:border-line2 hover:bg-panel2 hover:text-acid"
                      >
                        <Shield className="h-3.5 w-3.5 text-dim" /> Панель управления
                      </Link>
                    )}
                    <button
                      type="button"
                      onClick={logout}
                      className="mt-1 flex w-full items-center gap-2 border border-transparent px-3 py-2 font-mono text-xs text-danger transition hover:border-danger/50 hover:bg-rose-50"
                    >
                      <Logout className="h-3.5 w-3.5" /> Выйти <span aria-hidden="true" className="ml-auto text-dim">[x]</span>
                    </button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <Link to="/auth" className="btn-primary btn-sm h-9 whitespace-nowrap sm:px-4 sm:text-xs">
              Войти <span aria-hidden="true">→</span>
            </Link>
          )}

          <button
            type="button"
            onClick={() => setMenuOpen((value) => !value)}
            className="btn-ghost h-9 w-9 shrink-0 px-0 lg:hidden"
            aria-label="Открыть меню"
          >
            {menuOpen ? <Close className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {/* Mobile Drawer Menu (Page 6 Wireframe & Menu Nav spec) */}
      {menuOpen && (
        <div className="border-t border-line2 bg-panel px-4 py-4 lg:hidden">
          <form onSubmit={submitSearch} className="relative mb-4 md:hidden">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-acid" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="поиск по сигналу…"
              className="input h-10 pl-9 text-xs"
            />
          </form>

          <nav className="grid gap-1">
            <NavLink to="/" end className={navClass}>
              <span aria-hidden="true" className="text-acid/70">&gt;&gt;</span>
              <span>Главная</span>
            </NavLink>
            <NavLink to="/premium" className={navClass}>
              <Sparkles className="h-3.5 w-3.5 shrink-0 text-acid" />
              <span>Premium</span>
            </NavLink>
            <a
              href="#feed"
              onClick={() => setMenuOpen(false)}
              className="nav-link"
            >
              <Sliders className="h-3.5 w-3.5 shrink-0 text-acid" />
              <span>Фильтры</span>
            </a>
            {user && (
              <NavLink to="/bookmarks" className={navClass}>
                <Bookmark className="h-3.5 w-3.5 shrink-0 text-acid" />
                <span>Избранное</span>
              </NavLink>
            )}
            {user && (
              <NavLink to="/history" className={navClass}>
                <Chart className="h-3.5 w-3.5 shrink-0 text-acid" />
                <span>История</span>
              </NavLink>
            )}
            {user && (
              <NavLink to="/profile" className={navClass}>
                <UserIcon className="h-3.5 w-3.5 shrink-0 text-acid" />
                <span>Личный кабинет</span>
              </NavLink>
            )}
            {role === 'admin' && (
              <NavLink to="/admin" className={navClass}>
                <Shield className="h-3.5 w-3.5 shrink-0 text-acid" />
                <span>Админ-панель</span>
              </NavLink>
            )}
            {!user && (
              <Link to="/auth" className="btn-primary mt-2">
                Войти или зарегистрироваться
              </Link>
            )}
          </nav>
        </div>
      )}
    </header>
  )
}
