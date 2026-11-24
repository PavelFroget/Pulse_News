import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { CheckCircle, Close, Lock, Shield } from './Icons'
import { createSubscription, formatPrice } from '../api/subscriptions'
import { useAuth } from '../context/AuthContext'

const wait = (ms) => new Promise((resolve) => window.setTimeout(resolve, ms))

const onlyDigits = (value) => String(value || '').replace(/\D/g, '')

const formatCardNumber = (value) =>
  onlyDigits(value)
    .slice(0, 19)
    .replace(/(\d{4})(?=\d)/g, '$1 ')
    .trim()

const formatExpiry = (value) => {
  const digits = onlyDigits(value).slice(0, 4)
  if (digits.length <= 2) return digits
  return `${digits.slice(0, 2)}/${digits.slice(2)}`
}

function validate(form) {
  const number = onlyDigits(form.number)
  if (number !== '4242424242424242') {
    return { field: 'number', message: 'Используйте только тестовую карту 4242 4242 4242 4242. Не вводите настоящие платёжные данные.' }
  }
  if (!/^\d{2}\/\d{2}$/.test(form.expiry)) return { field: 'expiry', message: 'Введите срок действия в формате ММ/ГГ.' }
  const [month, year] = form.expiry.split('/').map(Number)
  const expiryDate = new Date(2000 + year, month, 1)
  if (month < 1 || month > 12) return { field: 'expiry', message: 'Проверьте месяц окончания действия карты.' }
  if (expiryDate <= new Date()) return { field: 'expiry', message: 'Срок действия карты истёк.' }
  if (onlyDigits(form.cvc).length < 3) return { field: 'cvc', message: 'Введите тестовый CVC/CVV (3–4 цифры).' }
  if (form.holder.trim().length < 2) return { field: 'holder', message: 'Укажите тестовое имя владельца карты.' }
  if (!/^\S+@\S+\.\S+$/.test(form.email.trim())) return { field: 'email', message: 'Укажите корректный email для чека.' }
  return null
}

function paymentErrorMessage(error, simulate) {
  if (simulate === 'declined' || error?.status === 402) {
    return 'Платёж отклонён банком. Подписка не активирована. Проверьте тестовые данные и повторите попытку.'
  }
  if (simulate === 'timeout' || [408, 504].includes(error?.status) || ['TypeError', 'AbortError', 'TimeoutError'].includes(error?.name)) {
    return 'Платёжный сервис не ответил вовремя. Подтверждение не получено. Проверьте статус подписки перед повторной попыткой.'
  }
  if (error?.status === 401) return 'Сессия истекла. Войдите в аккаунт и повторите оплату.'
  return error?.message || 'Не удалось провести платёж. Попробуйте ещё раз.'
}

export default function PaymentModal({
  open,
  plan,
  period = 'month',
  onClose,
  onSuccess,
  simulate = '',
}) {
  const { user } = useAuth()
  const [form, setForm] = useState({
    number: '',
    holder: '',
    expiry: '',
    cvc: '',
    email: '',
  })
  const [agree, setAgree] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [fieldError, setFieldError] = useState('')
  const [simulation, setSimulation] = useState(simulate)
  const dialogRef = useRef(null)
  const firstFieldRef = useRef(null)
  const errorRef = useRef(null)
  const requestVersionRef = useRef(0)
  const busyRef = useRef(busy)
  const onCloseRef = useRef(onClose)
  const onSuccessRef = useRef(onSuccess)
  const simulateRef = useRef(simulate)

  busyRef.current = busy
  onCloseRef.current = onClose
  onSuccessRef.current = onSuccess
  simulateRef.current = simulate

  useEffect(() => {
    requestVersionRef.current += 1
    setForm({
      number: '',
      holder: '',
      expiry: '',
      cvc: '',
      email: user?.email || '',
    })
    setAgree(false)
    setBusy(false)
    setError('')
    setFieldError('')
    setSimulation(simulateRef.current)
    busyRef.current = false
    if (!open) return

    const previousFocus = document.activeElement
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    firstFieldRef.current?.focus()
    // Портал находится вне #root: фон недоступен мыши, Tab и скринридеру.
    const root = document.getElementById('root')
    const previousInert = root?.inert
    if (root) root.inert = true

    const onKeyDown = (event) => {
      if (event.key === 'Escape' && !busyRef.current) {
        event.preventDefault()
        onCloseRef.current?.()
        return
      }
      if (event.key !== 'Tab') return
      const focusable = Array.from(dialogRef.current?.querySelectorAll(
        'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
      ) || []).filter((element) => element.getClientRects().length)
      if (!focusable.length) {
        event.preventDefault()
        dialogRef.current?.focus()
        return
      }
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && (document.activeElement === last || !dialogRef.current?.contains(document.activeElement))) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      requestVersionRef.current += 1
      document.body.style.overflow = previousOverflow
      if (root) root.inert = previousInert
      if (previousFocus?.isConnected) previousFocus.focus({ preventScroll: true })
    }
  }, [open, user?.id, user?.email])

  useEffect(() => {
    if (!error) return
    if (fieldError) dialogRef.current?.querySelector(`[name="${fieldError}"]`)?.focus()
    else errorRef.current?.focus()
  }, [error, fieldError])

  if (!open || !plan) return null

  const update = (key, value) => {
    setForm((prev) => ({ ...prev, [key]: value }))
    if (error) {
      setError('')
      setFieldError('')
    }
  }

  const submit = async (event) => {
    event.preventDefault()
    if (busyRef.current) return

    const validationError = validate(form)
    if (validationError) {
      setFieldError(validationError.field)
      setError(validationError.message)
      return
    }
    if (!agree) {
      setFieldError('consent')
      setError('Подтвердите согласие с офертой и условиями возврата.')
      return
    }

    busyRef.current = true
    setBusy(true)
    setError('')
    setFieldError('')
    const version = requestVersionRef.current

    if (simulation === 'declined' || simulation === 'timeout') {
      await wait(simulation === 'timeout' ? 1500 : 1000)
      if (version !== requestVersionRef.current) return
      busyRef.current = false
      setBusy(false)
      setError(paymentErrorMessage(null, simulation))
      return
    }

    try {
      const subscription = await createSubscription({
        planId: plan.id,
        period,
        plan,
      })
      if (version === requestVersionRef.current) onSuccessRef.current?.(subscription)
    } catch (err) {
      if (version !== requestVersionRef.current) return
      busyRef.current = false
      setBusy(false)
      setError(paymentErrorMessage(err, simulation))
    }
  }

  return createPortal(
    <div
      className="premium-modal-overlay"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose?.()
      }}
    >
      <div
        ref={dialogRef}
        className="premium-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="premium-payment-title"
        aria-describedby="premium-payment-description"
        tabIndex={-1}
      >
        <div className="premium-modal__head">
          <div>
            <p className="tech-acid">payment://demo</p>
            <h2 id="premium-payment-title" className="premium-modal__title font-display font-bold uppercase tracking-tight">
              Оформление Premium
            </h2>
          </div>
          <button
            type="button"
            className="premium-modal__close"
            onClick={() => !busy && onClose?.()}
            aria-label="Закрыть окно оплаты"
            disabled={busy}
          >
            <Close className="h-4 w-4" />
          </button>
        </div>

        <p id="premium-payment-description" className="premium-modal__description">
          Шаг 2 из 2 — демонстрация оплаты. Реальные деньги не списываются.
        </p>

        <p className="premium-demo-warning" role="note">
          Не вводите настоящие платёжные данные. Тестовая карта: <strong>4242 4242 4242 4242</strong>,
          любое тестовое имя, будущий срок действия и CVC 123.
        </p>

        <div className="premium-pay-summary">
          <div>
            <span className="premium-pay-summary__label">Тариф</span>
            <strong className="font-display font-bold uppercase tracking-tight">{plan.name}</strong>
            <span className="premium-pay-summary__meta">
              {period === 'year' ? 'оплата за год' : 'оплата за месяц'}
            </span>
          </div>
          <span className="premium-pay-summary__price font-display font-bold tracking-tight">{formatPrice(plan, period)}</span>
        </div>

        <form onSubmit={submit} className="premium-pay-form" autoComplete="off" noValidate>
          <label className="premium-field">
            <span>Номер карты</span>
            <div className="premium-field__control">
              <input
                ref={firstFieldRef}
                type="text"
                name="number"
                inputMode="numeric"
                autoComplete="off"
                maxLength={23}
                value={form.number}
                onChange={(event) => update('number', formatCardNumber(event.target.value))}
                placeholder="4242 4242 4242 4242"
                aria-invalid={fieldError === 'number'}
                aria-describedby={fieldError === 'number' ? 'premium-payment-error' : undefined}
                disabled={busy}
              />
              <span className="premium-field__icon" aria-hidden="true">
                <Lock className="h-4 w-4" />
              </span>
            </div>
          </label>

          <label className="premium-field">
            <span>Владелец карты</span>
            <input
              type="text"
              name="holder"
              autoComplete="off"
              maxLength={80}
              value={form.holder}
              onChange={(event) => update('holder', event.target.value.toUpperCase())}
              placeholder="IVAN IVANOV"
              aria-invalid={fieldError === 'holder'}
              aria-describedby={fieldError === 'holder' ? 'premium-payment-error' : undefined}
              disabled={busy}
            />
          </label>

          <div className="premium-pay-form__row">
            <label className="premium-field">
              <span>Срок действия</span>
              <input
                type="text"
                name="expiry"
                inputMode="numeric"
                autoComplete="off"
                maxLength={5}
                value={form.expiry}
                onChange={(event) => update('expiry', formatExpiry(event.target.value))}
                placeholder="12/28"
                aria-invalid={fieldError === 'expiry'}
                aria-describedby={fieldError === 'expiry' ? 'premium-payment-error' : undefined}
                disabled={busy}
              />
            </label>
            <label className="premium-field">
              <span>CVC / CVV</span>
              <input
                type="password"
                name="cvc"
                inputMode="numeric"
                autoComplete="off"
                maxLength={4}
                value={form.cvc}
                onChange={(event) => update('cvc', onlyDigits(event.target.value).slice(0, 4))}
                placeholder="•••"
                aria-invalid={fieldError === 'cvc'}
                aria-describedby={fieldError === 'cvc' ? 'premium-payment-error' : undefined}
                disabled={busy}
              />
            </label>
          </div>

          <label className="premium-field">
            <span>Email для чека</span>
            <input
              type="email"
              name="email"
              autoComplete="email"
              value={form.email}
              onChange={(event) => update('email', event.target.value)}
              placeholder="you@example.com"
              aria-invalid={fieldError === 'email'}
              aria-describedby={fieldError === 'email' ? 'premium-payment-error' : undefined}
              disabled={busy}
            />
          </label>

          <label className="premium-consent">
            <input
              type="checkbox"
              name="consent"
              aria-invalid={fieldError === 'consent'}
              aria-describedby={fieldError === 'consent' ? 'premium-payment-error' : undefined}
              checked={agree}
              onChange={(event) => {
                setAgree(event.target.checked)
                if (error) setError('')
                setFieldError('')
              }}
              disabled={busy}
            />
            <span>
              Я принимаю <a href="/legal" target="_blank" rel="noreferrer">оферту</a>,{' '}
              <a href="/terms" target="_blank" rel="noreferrer">условия сервиса</a> и{' '}
              <a href="/legal#refund" target="_blank" rel="noreferrer">правила возврата</a>.
            </span>
          </label>

          {error && (
            <div ref={errorRef} id="premium-payment-error" className="premium-alert premium-alert--error" role="alert" tabIndex={-1}>
              <strong>ERR://</strong> {error}
            </div>
          )}

          <label className="premium-field">
            <span>Результат демо-оплаты</span>
            <select value={simulation} onChange={(event) => {
              setSimulation(event.target.value)
              setError('')
              setFieldError('')
            }} disabled={busy}>
              <option value="">Успешная оплата</option>
              <option value="declined">Отказ банка</option>
              <option value="timeout">Тайм-аут</option>
            </select>
          </label>

          <div className="premium-pay-actions">
            <button type="button" onClick={() => !busy && onClose?.()} className="btn btn-secondary" disabled={busy}>
              Отмена
            </button>
            <button type="submit" className="btn btn-primary premium-pay-submit" disabled={busy} aria-busy={busy}>
              {busy ? (
                <>
                  <span className="premium-spinner premium-spinner--small" aria-hidden="true" />
                  Проводим платёж…
                </>
              ) : (
                <>
                  <Shield className="h-4 w-4" aria-hidden="true" />
                  Оплатить {formatPrice(plan, period)}
                </>
              )}
            </button>
          </div>

          <p className="premium-demo-note premium-demo-note--muted">
            <CheckCircle className="mr-1 inline h-3.5 w-3.5" aria-hidden="true" />
            Учебный проект: реальные списания не производятся. Тестовая карта — 4242 4242 4242 4242.
          </p>
        </form>
      </div>
    </div>,
    document.body,
  )
}
