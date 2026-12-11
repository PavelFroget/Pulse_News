import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { CheckCircle, Close, Shield } from './Icons'
import { createSubscription, formatPrice } from '../api/subscriptions'
import { useAuth } from '../context/AuthContext'

function paymentErrorMessage(error, simulate) {
  if (simulate === 'declined' || error?.status === 402) {
    return 'Имитатор отклонил тестовый платёж. Выберите успешную оплату для повторной попытки.'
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
  const [agree, setAgree] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [fieldError, setFieldError] = useState('')
  const [simulation, setSimulation] = useState(simulate)
  const checkoutKey = useRef(null)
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
    setAgree(false)
    setBusy(false)
    setError('')
    setFieldError('')
    setSimulation(simulateRef.current)
    busyRef.current = false
    checkoutKey.current = null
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

  const submit = async (event) => {
    event.preventDefault()
    if (busyRef.current) return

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

    try {
      if (simulation === 'timeout') throw new Error('Тестовый тайм-аут. Измените сценарий и повторите попытку.')
      checkoutKey.current ??= crypto.randomUUID()
      const subscription = await createSubscription({
        planId: plan.id,
        paymentMethodToken: simulation === 'declined' ? 'pm_declined' : 'pm_demo',
        idempotencyKey: checkoutKey.current,
      })
      if (version === requestVersionRef.current) onSuccessRef.current?.(subscription)
    } catch (err) {
      if (version !== requestVersionRef.current) return
      busyRef.current = false
      setBusy(false)
      if (err.status === 402) {
        checkoutKey.current = null
      }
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
            <p className="tech-acid">Демо-оплата</p>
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
          Учебная подписка в рублях. Выберите результат тестового платежа. Деньги с карты не списываются.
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
          <label className="premium-consent">
            <input
              type="checkbox"
              ref={firstFieldRef}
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
              checkoutKey.current = null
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
                  Проверить оплату {formatPrice(plan, period)}
                </>
              )}
            </button>
          </div>

          <p className="premium-demo-note premium-demo-note--muted">
            <CheckCircle className="mr-1 inline h-3.5 w-3.5" aria-hidden="true" />
            Автопродление использует тот же имитатор платежей.
          </p>
        </form>
      </div>
    </div>,
    document.body,
  )
}
