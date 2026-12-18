import { useRef, useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { Check, Lock, Mail, Pulse, Shield, Sparkles, UserIcon } from '../components/Icons'
import { useAuth } from '../context/AuthContext'
import { api } from '../lib/api'

const ENABLE_DEMO_AUTH = import.meta.env.VITE_ENABLE_DEMO_AUTH !== 'false'
const DEMO_ACCOUNTS = ENABLE_DEMO_AUTH ? [
  { label: 'Пользователь', email: 'user@pulsenews.local', password: 'Demo123!' },
  { label: 'Premium', email: 'premium@pulsenews.local', password: 'Demo123!' },
  { label: 'Админ', email: 'admin@pulsenews.local', password: 'Admin123!' },
] : []

const ASCII_FACE = String.raw`
        ▄▄▄▄▄▄▄▄▄▄▄
      ▄█▀          ▀█▄
     ██   ◢██    ██◣   ██
     ██   ◢██    ██◣   ██
      ▀█▄    ▀▀▀▀    ▄█▀
        ▀▀█▄▄    ▄▄█▀▀
           ▀▀▀▀▀▀▀▀
       identity://required
`

export default function AuthPage() {
  const { user, login, register } = useAuth()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const next = searchParams.get('next') || '/'
  const [mode, setMode] = useState('login') // 'login' | 'register' | 'forgot'
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [consent, setConsent] = useState(true)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const busyRef = useRef(false)

  // Password reset state
  const [resetToken, setResetToken] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [resetStep, setResetStep] = useState(1) // 1: request token, 2: confirm new password

  if (user) return <Navigate to={next} replace />

  const submit = async (event) => {
    event.preventDefault()
    if (busyRef.current) return
    busyRef.current = true
    setError('')
    setMessage('')
    setBusy(true)
    try {
      if (mode === 'login') {
        await login(email.trim(), password)
        navigate(next, { replace: true })
      } else if (mode === 'register') {
        await register({
          email: email.trim(),
          password,
          consent,
        })
        navigate(next, { replace: true })
      }
    } catch (err) {
      setError(err.message)
    } finally {
      busyRef.current = false
      setBusy(false)
    }
  }

  const handleResetRequest = async (e) => {
    e.preventDefault()
    setError('')
    setMessage('')
    setBusy(true)
    try {
      const data = await api('/auth/password-reset/request', {
        method: 'POST',
        body: { email: email.trim() },
      })
      setMessage(data.message || 'Инструкция по сбросу пароля отправлена')
      if (data.reset_token) {
        setResetToken(data.reset_token)
        setResetStep(2)
        setMessage('Демо-режим: токен сброса получен автоматически.')
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const handleResetConfirm = async (e) => {
    e.preventDefault()
    setError('')
    setMessage('')
    setBusy(true)
    try {
      const data = await api('/auth/password-reset/confirm', {
        method: 'POST',
        body: { token: resetToken.trim(), new_password: newPassword },
      })
      setMessage(data.message || 'Пароль успешно изменён! Войдите с новым паролем.')
      setMode('login')
      setPassword('')
      setResetStep(1)
      setResetToken('')
      setNewPassword('')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const demoLogin = async (account) => {
    setError('')
    setMessage('')
    setBusy(true)
    try {
      await login(account.email, account.password)
      navigate(next, { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="container-page py-8 sm:py-12">
      <div className="mx-auto grid max-w-5xl border-2 border-line2 bg-panel lg:grid-cols-[1fr_1.05fr]">
        {/* ======== brand panel ======== */}
        <div className="relative hidden flex-col justify-between overflow-hidden border-r border-line2 bg-[#0A0A0A] p-8 lg:flex">
          <div className="dither absolute inset-0 opacity-50" aria-hidden="true" />
          <div className="relative">
            <Link to="/" className="group flex items-center gap-2.5">
              <span className="grid h-9 w-9 place-items-center border border-acid bg-acid text-black transition group-hover:animate-flicker">
                <Pulse className="h-5 w-5" strokeWidth={2.2} />
              </span>
              <span className="font-display text-lg font-bold uppercase tracking-tight text-ink">
                Pulse<span className="text-acid">//</span>News
              </span>
            </Link>

            <p className="pixel mt-12 text-[10px] leading-relaxed text-acid" aria-hidden="true">
              AUTH://GATEWAY
            </p>
            <h1 className="mt-4 font-display text-5xl font-bold uppercase leading-[0.9] tracking-tight text-ink">
              Войдите<br />
              <span className="text-acid">в систему</span>
            </h1>
            <p className="mt-4 font-mono text-xs leading-6 text-fog">
              <span className="text-acid" aria-hidden="true">&gt;&gt;</span> Персональная лента, закладки,
              история чтения и ИИ-выжимки. Настройте интересы один раз — и получайте только важное.
            </p>

            <ul className="mt-8 space-y-2.5 font-mono text-xs text-slate-600">
              {[
                'Лента без дублей и информационного шума',
                'Гибкие фильтры по темам, регионам и источникам',
                'Закладки и синхронизация между устройствами',
                'ИИ-саммари и экспорт данных на Premium',
              ].map((item) => (
                <li key={item} className="flex items-start gap-2.5">
                  <span className="mt-px shrink-0 border border-acid/50 bg-acid/10 px-1 text-acid" aria-hidden="true">✓</span>
                  {item}
                </li>
              ))}
            </ul>
          </div>

          <div className="relative mt-10">
            <pre className="ascii text-[10px] leading-[1.2] text-acid/60 select-none" aria-hidden="true">{ASCII_FACE}</pre>
            <p className="mt-4 flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.18em] text-dim">
              <Shield className="h-4 w-4" /> пароли хранятся в защищённом виде (PBKDF2/Argon2)
            </p>
          </div>
        </div>

        {/* ======== form panel ======== */}
        <div className="p-6 sm:p-9">
          {mode !== 'forgot' && (
            <div className="flex border border-line2">
              {[
                { id: 'login', label: 'Вход в аккаунт' },
                { id: 'register', label: 'Регистрация' },
              ].map((tabItem) => (
                <button
                  key={tabItem.id}
                  type="button"
                  onClick={() => {
                    setMode(tabItem.id)
                    setError('')
                    setMessage('')
                  }}
                  className={`flex-1 px-3 py-2.5 font-mono text-[11px] font-semibold uppercase tracking-[0.12em] transition ${
                    mode === tabItem.id
                      ? 'bg-acid text-black font-bold'
                      : 'bg-transparent text-fog hover:bg-panel2 hover:text-acid'
                  }`}
                >
                  <span aria-hidden="true" className="mr-1 opacity-60">{mode === tabItem.id ? '■' : '□'}</span>
                  {tabItem.label}
                </button>
              ))}
            </div>
          )}

          {mode === 'forgot' ? (
            /* ================= FORGOT PASSWORD MODE (Wireframe Page 3) ================= */
            <div>
              <button
                type="button"
                onClick={() => {
                  setMode('login')
                  setError('')
                  setMessage('')
                }}
                className="tech text-acid hover:underline mb-4 inline-block"
              >
                &lt;&lt; Вернуться к авторизации
              </button>

              <h2 className="font-display text-3xl font-bold uppercase tracking-tight text-ink">
                Восстановление доступа
              </h2>
              <p className="mt-1.5 font-mono text-xs text-fog">
                {resetStep === 1
                  ? 'Введите email, указанный при регистрации, для получения токена сброса.'
                  : 'Введите новый пароль для вашей учётной записи.'}
              </p>

              {message && (
                <div className="mt-4 flex items-center gap-2 border border-acid/50 bg-brand-50 px-3.5 py-2.5 font-mono text-xs text-slate-600">
                  <Check className="h-4 w-4 shrink-0 text-acid" /> {message}
                </div>
              )}

              {error && (
                <div className="mt-4 border border-danger/60 bg-rose-50 px-3.5 py-2.5 font-mono text-xs text-danger">
                  <span className="font-bold">ERR://</span> {error}
                </div>
              )}

              {resetStep === 1 ? (
                <form onSubmit={handleResetRequest} className="mt-6 space-y-4">
                  <label className="block">
                    <span className="label">Email аккаунта</span>
                    <span className="relative block">
                      <Mail className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-acid/70" />
                      <input
                        type="email"
                        required
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        placeholder="you@example.com"
                        className="input pl-10"
                      />
                    </span>
                  </label>

                  <button
                    type="submit"
                    disabled={busy || !email}
                    className="btn-primary w-full"
                  >
                    {busy ? 'Отправляем…' : 'Запросить токен сброса'}
                  </button>
                </form>
              ) : (
                <form onSubmit={handleResetConfirm} className="mt-6 space-y-4">
                  <label className="block">
                    <span className="label">Токен сброса</span>
                    <input
                      type="text"
                      required
                      value={resetToken}
                      onChange={(e) => setResetToken(e.target.value)}
                      placeholder="Вставьте токен из письма"
                      className="input"
                    />
                  </label>

                  <label className="block">
                    <span className="label">Новый пароль</span>
                    <span className="relative block">
                      <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-acid/70" />
                      <input
                        type="password"
                        required
                        minLength={8}
                        value={newPassword}
                        onChange={(e) => setNewPassword(e.target.value)}
                        placeholder="Минимум 8 символов"
                        className="input pl-10"
                      />
                    </span>
                    <span className="tech mt-1.5 block normal-case tracking-normal">
                      8+ символов, минимум 3 группы: строчные, заглавные, цифры, спецсимволы.
                    </span>
                  </label>

                  <button
                    type="submit"
                    disabled={busy || !resetToken || !newPassword}
                    className="btn-primary w-full"
                  >
                    {busy ? 'Сохраняем…' : 'Установить новый пароль'}
                  </button>
                </form>
              )}
            </div>
          ) : (
            /* ================= LOGIN & REGISTER FORMS ================= */
            <div>
              <h2 className="mt-6 font-display text-3xl font-bold uppercase tracking-tight text-ink">
                {mode === 'login' ? 'С возвращением' : 'Создайте аккаунт'}
              </h2>
              <p className="mt-1.5 font-mono text-xs text-fog">
                {mode === 'login'
                  ? <><span className="text-acid" aria-hidden="true">login:_</span> войдите, чтобы продолжить читать с персональной лентой.</>
                  : <><span className="text-acid" aria-hidden="true">register:_</span> это займёт меньше минуты.</>}
              </p>

              {message && (
                <div className="mt-4 flex items-center gap-2 border border-acid/50 bg-brand-50 px-3.5 py-2.5 font-mono text-xs text-slate-600">
                  <Check className="h-4 w-4 shrink-0 text-acid" /> {message}
                </div>
              )}

              {error && (
                <div className="mt-4 border border-danger/60 bg-rose-50 px-3.5 py-2.5 font-mono text-xs leading-5 text-danger">
                  <span className="font-bold">ERR://</span> {error}
                </div>
              )}

              {!ENABLE_DEMO_AUTH && (
                <p className="mt-4 font-mono text-xs text-fog">
                  Тестовый стенд: используйте вымышленный email и уникальный пароль.
                </p>
              )}

              <form onSubmit={submit} className="mt-6 space-y-4">
                <label className="block">
                  <span className="label">Email</span>
                  <span className="relative block">
                    <Mail className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-acid/70" />
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(event) => setEmail(event.target.value)}
                      placeholder="you@example.com"
                      className="input pl-10"
                      autoComplete="email"
                    />
                  </span>
                </label>

                <div className="block">
                  <div className="flex items-center justify-between">
                    <label htmlFor="auth-password" className="label">Пароль</label>
                    {ENABLE_DEMO_AUTH && mode === 'login' && (
                      <button
                        type="button"
                        onClick={() => {
                          setMode('forgot')
                          setError('')
                          setMessage('')
                        }}
                        className="tech text-acid hover:underline"
                      >
                        Забыли пароль?
                      </button>
                    )}
                  </div>
                  <span className="relative block">
                    <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-acid/70" />
                    <input
                      id="auth-password"
                      type="password"
                      required
                      minLength={8}
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                      placeholder={mode === 'register' ? 'Минимум 8 символов' : '••••••••'}
                      className="input pl-10"
                      autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                    />
                  </span>
                  {mode === 'register' && (
                    <span className="tech mt-1.5 block normal-case tracking-normal">
                      8+ символов, минимум 3 группы: строчные, заглавные, цифры, спецсимволы.
                    </span>
                  )}
                </div>

                {mode === 'register' && (
                  <label className="flex items-start gap-2.5 font-mono text-[11px] leading-5 text-fog">
                    <input
                      type="checkbox"
                      checked={consent}
                      onChange={(event) => setConsent(event.target.checked)}
                    />
                    <span>Я согласен с правилами обработки персональных данных и условиями сервиса.</span>
                  </label>
                )}

                <button type="submit" disabled={busy || (mode === 'register' && !consent)} className="btn-primary w-full">
                  {busy ? 'Подождите…' : mode === 'login' ? 'Войти в аккаунт' : 'Создать аккаунт'}
                </button>
              </form>

              {ENABLE_DEMO_AUTH && (
                <div className="mt-7">
                  <div className="flex items-center gap-3">
                    <span className="h-px flex-1 bg-line2" />
                    <span className="tech">demo_access</span>
                    <span className="h-px flex-1 bg-line2" />
                  </div>
                  <div className="mt-3 grid grid-cols-2 gap-2">
                    {DEMO_ACCOUNTS.map((account) => (
                      <button
                        key={account.email}
                        type="button"
                        onClick={() => demoLogin(account)}
                        disabled={busy}
                        className="border border-line2 px-3 py-2.5 font-mono text-xs font-semibold text-slate-600 transition hover:border-acid hover:text-acid"
                      >
                        <span aria-hidden="true" className="mr-1 text-acid/50">&gt;</span>
                        {account.label}
                      </button>
                    ))}
                  </div>
                  <p className="tech mt-3 text-center normal-case tracking-normal">
                    демо-пароли: Demo123! и Admin123! для администратора
                  </p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
