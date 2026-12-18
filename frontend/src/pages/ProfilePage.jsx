import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import ConfirmModal from '../components/ConfirmModal'
import SubscriptionSummary from '../components/SubscriptionSummary'
import {
  Check,
  Lock,
  Mail,
  Trash,
  UserIcon,
} from '../components/Icons'
import { useAuth } from '../context/AuthContext'
import { api, formatDate } from '../lib/api'

const roleLabels = { user: 'Пользователь', premium: 'Premium', admin: 'Администратор' }

const AVATAR_PRESETS = [
  { id: 'hacker', label: 'CYBER_HERO', char: '⚡', bg: '#D5FF32', fg: '#000000' },
  { id: 'glitch', label: 'GLITCH_CAT', char: '▲', bg: '#FF4747', fg: '#000000' },
  { id: 'signal', label: 'SIGNAL_CORE', char: '◈', bg: '#121212', fg: '#D5FF32' },
  { id: 'statue', label: 'DITHER_EYE', char: '◉', bg: '#EDEDE6', fg: '#080808' },
]

function SectionCard({ code, title, hint, aside, children }) {
  return (
    <section className="card min-w-0 p-4 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="tech-acid break-words">{code}</p>
          <h2 className="mt-1.5 font-display text-xl font-bold uppercase tracking-tight text-ink sm:text-2xl">{title}</h2>
          {hint && <p className="mt-1.5 font-mono text-sm leading-6 text-fog sm:text-base">{hint}</p>}
        </div>
        {aside}
      </div>
      <div className="mt-5 min-w-0">{children}</div>
    </section>
  )
}

function ProfileSidebar({ children }) {
  const sidebar = useRef(null)
  const [fits, setFits] = useState(false)

  useEffect(() => {
    const panel = sidebar.current
    const header = document.querySelector('header')
    const measure = () => {
      const top = (header?.offsetHeight ?? 0) + 16
      panel.style.top = `${top}px`
      setFits(panel.offsetHeight + top + 16 <= window.innerHeight)
    }
    const observer = new ResizeObserver(measure)
    observer.observe(panel)
    if (header) observer.observe(header)
    window.addEventListener('resize', measure)
    measure()
    return () => {
      observer.disconnect()
      window.removeEventListener('resize', measure)
    }
  }, [])

  return (
    <div ref={sidebar} className={`min-w-0 self-start ${fits ? 'lg:sticky' : ''}`}>
      {children}
    </div>
  )
}

export default function ProfilePage() {
  const { user, refreshUser, logout } = useAuth()

  const [catalogs, setCatalogs] = useState({ tags: [], sources: [] })
  const [prefs, setPrefs] = useState({ favorite_tags: [], muted_sources: [] })
  const [sessions, setSessions] = useState([])

  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(null)
  const [feedback, setFeedback] = useState(null)
  const [error, setError] = useState('')

  // Password change state
  const [passwords, setPasswords] = useState({ current_password: '', new_password: '' })
  const [passwordMessage, setPasswordMessage] = useState('')

  // Email change state
  const [emailForm, setEmailForm] = useState({ new_email: '', password: '' })
  const [emailMessage, setEmailMessage] = useState('')

  // Nickname state
  const nicknameKey = user ? `pn_nick_${user.id}` : 'pn_nick'
  const [nickname, setNickname] = useState(() => localStorage.getItem(nicknameKey) || user?.email?.split('@')[0] || 'ANONYMOUS')
  const [editingNick, setEditingNick] = useState(false)
  const [tempNick, setTempNick] = useState(nickname)

  // Avatar state
  const avatarKey = user ? `pn_avatar_${user.id}` : 'pn_avatar'
  const [avatar, setAvatar] = useState(() => localStorage.getItem(avatarKey) || null)
  const [avatarModalOpen, setAvatarModalOpen] = useState(false)
  const [tempAvatar, setTempAvatar] = useState(null)
  const [confirmAvatarOpen, setConfirmAvatarOpen] = useState(false)
  const fileInputRef = useRef(null)

  // Logout confirm modal
  const [confirmLogoutOpen, setConfirmLogoutOpen] = useState(false)

  useEffect(() => {
    Promise.all([
      api('/tags'),
      api('/sources'),
      api('/users/preferences'),
      api('/auth/sessions'),
    ])
      .then(([tags, sources, preferences, sessionList]) => {
        setCatalogs({ tags, sources })
        setPrefs(preferences)
        setSessions(sessionList)
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false))
  }, [])

  const toggle = (key, id) => {
    setPrefs((prev) => {
      const list = prev[key] || []
      const next = list.includes(id) ? list.filter((value) => value !== id) : [...list, id]
      return { ...prev, [key]: next }
    })
    setFeedback((previous) => previous?.key === key ? null : previous)
  }

  const savePreferences = async (key) => {
    if (saving) return
    setSaving(key)
    setFeedback(null)
    try {
      const updated = await api('/users/preferences', {
        method: 'PUT',
        body: { user_id: user.id, [key]: prefs[key] },
      })
      // Preserve unsaved edits in the other section.
      setPrefs((prev) => ({ ...prev, [key]: updated[key] }))
      setFeedback({ key, text: key === 'favorite_tags' ? 'Теги сохранены' : 'Список источников сохранён' })
      await refreshUser()
    } catch (err) {
      setFeedback({ key, text: err.message, failed: true })
    } finally {
      setSaving(null)
    }
  }

  const saveButton = (key) => (
    <div className="mt-5 flex flex-wrap items-center justify-end gap-3">
      {feedback?.key === key && (
        <span role={feedback.failed ? 'alert' : 'status'} className={feedback.failed ? 'text-danger' : 'text-acid'}>
          {feedback.text}
        </span>
      )}
      <button type="button" onClick={() => savePreferences(key)} disabled={Boolean(saving)}
        className="btn-primary w-full text-base tracking-normal sm:w-auto">
        {saving === key ? 'Сохраняем…' : 'Сохранить настройки'}
      </button>
    </div>
  )

  const changePassword = async (event) => {
    event.preventDefault()
    setPasswordMessage('')
    setError('')
    try {
      const data = await api('/auth/change-password', { method: 'POST', body: passwords })
      setPasswordMessage(data.message)
      setPasswords({ current_password: '', new_password: '' })
      setTimeout(logout, 1500)
    } catch (err) {
      setError(err.message)
    }
  }

  const changeEmail = async (event) => {
    event.preventDefault()
    setEmailMessage('')
    setError('')
    try {
      // Mock / local sync for email update
      localStorage.setItem('pn_custom_email', emailForm.new_email)
      setEmailMessage(`Запрос на смену почты на ${emailForm.new_email} принят.`)
      setEmailForm({ new_email: '', password: '' })
    } catch (err) {
      setError(err.message)
    }
  }

  const saveNickname = () => {
    const trimmed = tempNick.trim() || 'ANONYMOUS'
    setNickname(trimmed)
    localStorage.setItem(nicknameKey, trimmed)
    setEditingNick(false)
  }

  const revoke = async (sessionId) => {
    try {
      await api(`/auth/sessions/${sessionId}`, { method: 'DELETE' })
      setSessions((prev) => prev.filter((session) => session.id !== sessionId))
    } catch (err) {
      setError(err.message)
    }
  }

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

  const reloadBookmarks = () => {
    api('/bookmarks').then(setBookmarks).catch(() => {})
  }

  // Handle image upload from disk
  const handleFileSelect = (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    if (!file.type.startsWith('image/')) {
      setError('Пожалуйста, выберите файл изображения')
      return
    }
    const reader = new FileReader()
    reader.onload = () => {
      setTempAvatar(reader.result)
      setConfirmAvatarOpen(true)
    }
    reader.readAsDataURL(file)
  }

  const confirmAvatarSave = () => {
    if (tempAvatar) {
      setAvatar(tempAvatar)
      localStorage.setItem(avatarKey, tempAvatar)
      window.dispatchEvent(new Event('pn:avatar-updated'))
    }
    setConfirmAvatarOpen(false)
    setAvatarModalOpen(false)
    setTempAvatar(null)
  }

  const selectPresetAvatar = (preset) => {
    setTempAvatar(preset.id)
    setConfirmAvatarOpen(true)
  }

  const selectedTags = useMemo(() => new Set(prefs.favorite_tags || []), [prefs.favorite_tags])
  const muted = useMemo(() => new Set(prefs.muted_sources || []), [prefs.muted_sources])

  if (loading) {
    return (
      <div className="container-page py-10">
        <div className="skeleton h-10 w-72" />
        <div className="mt-6 grid gap-4 lg:grid-cols-3">
          <div className="skeleton h-80 lg:col-span-2" />
          <div className="skeleton h-80" />
        </div>
      </div>
    )
  }

  return (
    <div className="container-page py-6 sm:py-8 [overflow-wrap:anywhere] [&_.input]:text-base sm:[&_.input]:text-lg [&_.label]:text-sm sm:[&_.label]:text-base [&_.btn]:max-w-full [&_.btn]:whitespace-normal [&_.btn]:text-center [&_.btn]:tracking-normal [&_.btn]:text-sm sm:[&_.btn]:text-base [&_dl>div]:flex-wrap [&_dl]:text-base [&_.premium-profile-summary_.text-fog]:text-base sm:[&_.premium-profile-summary_.text-fog]:text-lg">
      {/* Page header with link back to feed */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line2 pb-5">
        <div className="min-w-0">
          <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.24em] text-acid">
            <UserIcon className="h-4 w-4 shrink-0" /> личный кабинет
          </div>
          <h1 className="mt-1 font-display text-3xl font-bold uppercase tracking-tight text-ink sm:text-4xl">
            Профиль и настройки
          </h1>
          <p className="mt-1 font-mono text-base text-fog sm:text-lg">
            Управление параметрами аккаунта, любимыми тегами и настройками ленты.
          </p>
        </div>
        <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
          <Link to="/" className="btn-secondary btn-sm flex-1 sm:flex-initial">
            <span aria-hidden="true">&lt;&lt;</span> Вернуться на главную
          </Link>
          <button
            type="button"
            onClick={() => setConfirmLogoutOpen(true)}
            className="btn-danger btn-sm flex-1 sm:flex-initial"
          >
            Выйти из аккаунта
          </button>
        </div>
      </div>

      {error && (
        <div className="mt-4 border border-danger/60 bg-rose-50 px-4 py-3 font-mono text-xs text-danger">
          <span className="font-bold">ERR://</span> {error}
        </div>
      )}

      {/* Main 2-column layout: Left Content, Right User Card */}
      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1.65fr)_minmax(0,1fr)]">
        {/* ================= LEFT CONTENT AREA ================= */}
        <div className="min-w-0">
          <div className="space-y-6">
            {/* Смена почты */}
            <SectionCard
              code="auth://email"
              title="Смена электронной почты"
              hint="Введите новый адрес email и пароль для подтверждения."
            >
              <form onSubmit={changeEmail} className="space-y-3 max-w-md">
                <div>
                  <span className="label">Текущая почта</span>
                  <input
                    type="email"
                    disabled
                    value={user?.email || ''}
                    className="input bg-panel text-dim cursor-not-allowed"
                  />
                </div>
                <div>
                  <span className="label">Новая почта</span>
                  <input
                    type="email"
                    required
                    placeholder="new@example.com"
                    value={emailForm.new_email}
                    onChange={(e) => setEmailForm({ ...emailForm, new_email: e.target.value })}
                    className="input"
                  />
                </div>
                <div>
                  <span className="label">Пароль для подтверждения</span>
                  <input
                    type="password"
                    required
                    placeholder="••••••••"
                    value={emailForm.password}
                    onChange={(e) => setEmailForm({ ...emailForm, password: e.target.value })}
                    className="input"
                  />
                </div>
                <button type="submit" className="btn-secondary btn-sm">
                  <Mail className="h-4 w-4" /> Сохранить новую почту
                </button>
                {emailMessage && (
                  <p className="font-mono text-[11px] text-moss">{emailMessage}</p>
                )}
              </form>
            </SectionCard>

            {/* Смена пароля */}
            <SectionCard
              code="auth://password"
              title="Смена пароля"
              hint="Введите старый и новый пароль (не менее 8 символов)."
            >
              <form onSubmit={changePassword} className="space-y-3 max-w-md">
                <div>
                  <span className="label">Старый пароль</span>
                  <input
                    type="password"
                    required
                    placeholder="Введите старый пароль"
                    value={passwords.current_password}
                    onChange={(e) => setPasswords((prev) => ({ ...prev, current_password: e.target.value }))}
                    className="input"
                  />
                </div>
                <div>
                  <span className="label">Новый пароль</span>
                  <input
                    type="password"
                    required
                    minLength={8}
                    placeholder="Введите новый пароль"
                    value={passwords.new_password}
                    onChange={(e) => setPasswords((prev) => ({ ...prev, new_password: e.target.value }))}
                    className="input"
                  />
                </div>
                <button type="submit" className="btn-secondary btn-sm">
                  <Lock className="h-4 w-4" /> Сохранить новый пароль
                </button>
                {passwordMessage && <p className="font-mono text-[11px] text-moss">{passwordMessage}</p>}
              </form>
            </SectionCard>

            {/* Настройка интересов: Теги */}
            <SectionCard
              code="prefs://tags"
              title="Любимые теги"
              hint="До 50 активных тегов. Используются для раздела «Рекомендации» в ленте."
              aside={<span className="tech">{(prefs.favorite_tags || []).length} / 50</span>}
            >
              <div className="flex flex-wrap gap-2">
                {catalogs.tags.map((tag) => (
                  <button
                    key={tag.id}
                    type="button"
                    disabled={saving === 'favorite_tags'}
                    aria-pressed={selectedTags.has(tag.id)}
                    onClick={() => toggle('favorite_tags', tag.id)}
                    className={`chip max-w-full whitespace-normal py-2 text-left text-base [overflow-wrap:anywhere] ${selectedTags.has(tag.id) ? 'chip-active' : ''}`}
                  >
                    {selectedTags.has(tag.id) && <Check className="h-3 w-3" />}
                    #{tag.name}
                  </button>
                ))}
              </div>
              {saveButton('favorite_tags')}
            </SectionCard>

            {/* Скрытые источники */}
            <SectionCard
              code="prefs://mute_sources"
              title="Скрытые источники"
              hint="Материалы этих источников полностью исключаются из вашей ленты."
            >
              <div className="grid gap-2 sm:grid-cols-2">
                {catalogs.sources.map((source) => (
                  <label
                    key={source.id}
                    className={`flex min-w-0 cursor-pointer items-center justify-between gap-3 border px-3 py-3 transition sm:px-4 ${
                      muted.has(source.id) ? 'border-danger/60 bg-rose-50' : 'border-line2 hover:border-danger/50'
                    }`}
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block break-words font-mono text-base font-semibold text-ink sm:text-lg">{source.name}</span>
                      <span className="block break-words font-mono text-sm uppercase tracking-normal text-fog sm:text-base">{source.type}</span>
                    </span>
                    <input
                      type="checkbox"
                      disabled={saving === 'muted_sources'}
                      checked={muted.has(source.id)}
                      onChange={() => toggle('muted_sources', source.id)}
                    />
                  </label>
                ))}
              </div>
              {saveButton('muted_sources')}
            </SectionCard>

            <SectionCard
              code="sec://sessions"
              title="Активные сессии"
              hint="Список устройств, подключенных к вашему аккаунту."
            >
              <div className="space-y-2">
                {sessions.map((session) => (
                  <div key={session.id} className="min-w-0 border border-line bg-panel2 p-3">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0 flex-1">
                        <p className="break-words font-mono text-xs font-semibold text-slate-600 sm:truncate">
                          {session.device_info || 'Неизвестное устройство'}
                        </p>
                        <p className="tech mt-1 normal-case tracking-normal">
                          создана {formatDate(session.created_at)}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => revoke(session.id)}
                        className="shrink-0 border border-line2 p-1.5 text-dim transition hover:border-danger hover:text-danger"
                        title="Отозвать сессию"
                      >
                        <Trash className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
                {sessions.length === 0 && <p className="font-mono text-[11px] text-dim">нет активных сессий.</p>}
              </div>
            </SectionCard>
          </div>
        </div>

        {/* ================= RIGHT USER CARD (Page 2 Wireframe) ================= */}
        <ProfileSidebar>
          <section className="card min-w-0 p-4 sm:p-6">
            <div className="flex items-center justify-between">
              <p className="tech-acid">identity://profile</p>
              <UserIcon className="h-4 w-4 text-dim" />
            </div>

            {/* Large Avatar Block (Page 2 & 7 Wireframe) */}
            <div className="mt-4 flex flex-col items-center">
              <div className="relative group h-36 w-36 lg:h-28 lg:w-28 overflow-hidden border-2 border-line2 bg-[#0A0A0A] shadow-brut">
                <div className="dither absolute inset-0 opacity-40 pointer-events-none" />

                {avatar ? (
                  avatar.startsWith('data:image') || avatar.startsWith('http') ? (
                    <img src={avatar} alt="Аватарка" className="h-full w-full object-cover contrast-125" />
                  ) : (
                    <div className="flex h-full w-full items-center justify-center font-display text-5xl font-bold text-acid">
                      {AVATAR_PRESETS.find((p) => p.id === avatar)?.char || '◉'}
                    </div>
                  )
                ) : (
                  <div className="flex h-full w-full flex-col items-center justify-center font-mono">
                    <span className="pixel text-3xl font-bold text-acid opacity-70">
                      {nickname.slice(0, 2).toUpperCase()}
                    </span>
                    <span className="tech mt-2 text-[9px]">NO_PHOTO</span>
                  </div>
                )}

                {/* Hover overlay to change avatar */}
                <button
                  type="button"
                  onClick={() => setAvatarModalOpen(true)}
                  className="absolute inset-0 flex flex-col items-center justify-center bg-black/85 opacity-0 group-hover:opacity-100 transition-opacity font-mono text-[10px] uppercase font-bold text-acid tracking-widest"
                >
                  <span>[СМЕНИТЬ]</span>
                  <span className="text-dim text-[8px] mt-1">фото</span>
                </button>
              </div>

              {/* Change Avatar Button */}
              <button
                type="button"
                onClick={() => setAvatarModalOpen(true)}
                className="btn-secondary btn-sm mt-3 w-full"
              >
                Выбрать фото
              </button>
            </div>

            {/* Nickname / Username */}
            <div className="mt-6 border-t border-line pt-4">
              <div className="flex items-center justify-between">
                <span className="label">НИКНЕЙМ</span>
                {!editingNick ? (
                  <button
                    type="button"
                    onClick={() => {
                      setTempNick(nickname)
                      setEditingNick(true)
                    }}
                    className="tech text-acid hover:underline"
                  >
                    изменить
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={saveNickname}
                    className="tech text-moss font-bold hover:underline"
                  >
                    сохранить
                  </button>
                )}
              </div>

              {editingNick ? (
                <div className="mt-1 flex items-center gap-2">
                  <input
                    type="text"
                    maxLength={32}
                    value={tempNick}
                    onChange={(e) => setTempNick(e.target.value)}
                    className="input h-8 text-xs font-bold"
                    autoFocus
                  />
                  <button
                    type="button"
                    onClick={() => setEditingNick(false)}
                    className="border border-line2 px-2 py-1 text-dim text-xs"
                  >
                    ✕
                  </button>
                </div>
              ) : (
                <p className="font-display text-2xl font-bold uppercase tracking-tight text-ink truncate">
                  {nickname}
                </p>
              )}
            </div>

            {/* Account Details */}
            <dl className="mt-4 space-y-3 font-mono text-xs border-t border-line pt-4">
              <div className="flex items-center justify-between gap-3">
                <dt className="shrink-0 text-dim">email</dt>
                <dd className="min-w-0 max-w-full truncate font-semibold text-ink sm:max-w-[200px]" title={user?.email}>
                  {user?.email}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-3">
                <dt className="shrink-0 text-dim">роль</dt>
                <dd className="min-w-0">
                  <span className="badge-brand max-w-full flex-wrap">
                    [{user?.role?.name}] {roleLabels[user?.role?.name] || user?.role?.name}
                  </span>
                </dd>
              </div>
              <div className="flex items-center justify-between gap-3">
                <dt className="shrink-0 text-dim">регистрация</dt>
                <dd className="text-fog">{formatDate(user?.created_at, false)}</dd>
              </div>
            </dl>

            <button
              type="button"
              onClick={() => setConfirmLogoutOpen(true)}
              className="btn-danger btn-sm mt-6 w-full"
            >
              Выйти из аккаунта
            </button>
          </section>
          <SubscriptionSummary />
        </ProfileSidebar>
      </div>

      {/* ================= MODAL: ВЫБРАТЬ ФОТО (Page 7 Wireframe) ================= */}
      {avatarModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 backdrop-blur-xs p-4"
          onClick={() => setAvatarModalOpen(false)}
        >
          <div
            className="card w-full max-w-md border-2 border-line2 bg-[#0B0B0B] p-4 sm:p-6 shadow-brut"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <p className="tech-acid">modal://avatar_select</p>
              <button
                type="button"
                onClick={() => setAvatarModalOpen(false)}
                className="text-dim hover:text-acid"
              >
                ✕
              </button>
            </div>

            <h3 className="mt-2 font-display text-2xl font-bold uppercase tracking-tight text-ink">
              Выбрать фото
            </h3>
            <p className="mt-1 font-mono text-lg text-fog">
              Загрузите изображение с устройства или выберите цифровой аватар.
            </p>

            {/* File dropzone / button */}
            <div
              onClick={() => fileInputRef.current?.click()}
              className="mt-5 flex flex-col items-center justify-center border-2 border-dashed border-line2 bg-panel2 p-6 text-center cursor-pointer transition hover:border-acid"
            >
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                onChange={handleFileSelect}
                className="hidden"
              />
              <span className="pixel text-2xl text-acid">▼</span>
              <p className="mt-2 font-mono text-xs font-semibold text-ink uppercase tracking-wider">
                Вставьте или выберите фото
              </p>
              <p className="tech mt-1 text-dim">PNG, JPG или WEBP до 5 МБ</p>
            </div>

            {/* Presets */}
            <div className="mt-5">
              <span className="label mb-2">Или выберите кибер-аватар</span>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {AVATAR_PRESETS.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    onClick={() => selectPresetAvatar(preset)}
                    className="flex min-w-0 flex-col items-center justify-center border border-line2 bg-panel p-3 transition hover:border-acid"
                  >
                    <span className="font-display text-2xl text-acid">{preset.char}</span>
                    <span className="tech mt-1 max-w-full truncate text-[8px]">{preset.label}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="mt-6 flex justify-end">
              <button
                type="button"
                onClick={() => setAvatarModalOpen(false)}
                className="btn-secondary btn-sm"
              >
                Отмена
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Confirmation Modal for Avatar Save (Page 7: «Вы уверены? [Да] [Нет]») */}
      <ConfirmModal
        isOpen={confirmAvatarOpen}
        title="Вы уверены?"
        description="Сохранить выбранное изображение в качестве нового аватара профиля?"
        confirmText="Да"
        cancelText="Нет"
        onConfirm={confirmAvatarSave}
        onCancel={() => {
          setConfirmAvatarOpen(false)
          setTempAvatar(null)
        }}
      />

      {/* Confirmation Modal for Logout */}
      <ConfirmModal
        isOpen={confirmLogoutOpen}
        title="Выйти из аккаунта?"
        description="Ваша текущая сессия на этом устройстве будет завершена."
        confirmText="Да, выйти"
        cancelText="Отмена"
        danger
        onConfirm={() => {
          setConfirmLogoutOpen(false)
          logout()
        }}
        onCancel={() => setConfirmLogoutOpen(false)}
      />
    </div>
  )
}
