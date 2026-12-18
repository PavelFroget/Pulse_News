import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import FeatureCompare from '../components/FeatureCompare'
import PaymentModal from '../components/PaymentModal'
import PricingCard from '../components/PricingCard'
import { Calendar, Check, CheckCircle, Lock, Shield, Sparkles, TrendUp } from '../components/Icons'
import { useAuth } from '../context/AuthContext'
import { formatDate } from '../lib/api'
import {
  BILLING_PERIODS,
  LOCAL_PLANS,
  fetchMySubscription,
  cancelSubscription,
  fetchPlans,
  formatMoney,
  formatPrice,
  formatSubscriptionPrice,
  getAnnualSavings,
  getBillingPeriod,
  getPlan,
  planIdForPeriod,
  rememberCheckout,
  takeRememberedCheckout,
} from '../api/subscriptions'
import premiumHero from '../assets/premium-hero.png'

const HERO_FEATURES = [
  'Более глубокий и расширенный поиск по фильтрам, чтобы читать только то, что нравится, и без оговорок!',
  'Отсутствие рекламы.',
]

const FAQ_ITEMS = [
  {
    id: 'what',
    question: 'Что входит в Premium?',
    answer:
      'Расширенный поиск по фильтрам, рекомендации без ограничений, эксклюзивные подборки, отключение рекламы, безлимитная история чтения, экспорт закладок и приоритетная поддержка.',
  },
  {
    id: 'cancel',
    question: 'Можно ли отменить подписку?',
    answer:
      'Отключите автопродление на странице подписки. Премиум сохранится до конца оплаченного периода. Вопросы отмены и возврата можно отправить на support@pulsenews.local.',
  },
  {
    id: 'refund',
    question: 'Как вернуть деньги?',
    answer:
      'Демонстрационные условия: запрос в течение 14 дней после оплаты, если расширенными функциями не воспользовались. Контакт — support@pulsenews.local. В учебной версии реальных списаний и возвратов нет.',
  },
  {
    id: 'charge',
    question: 'Когда списываются деньги?',
    answer:
      'Первый тестовый платёж подтверждает оформление. Следующий тестовый платёж запланирован после окончания оплаченного периода, если включено автопродление.',
  },
  {
    id: 'secure',
    question: 'Безопасно ли платить?',
    answer:
      'Для оформления достаточно выбрать результат тестового платежа. Данные карты не запрашиваются.',
  },
  {
    id: 'after',
    question: 'Что будет после окончания подписки?',
    answer:
      'После окончания подписки страница покажет статус «Истекла» и предложит тарифы снова. Закладки и настройки сохранятся; доступ к экспорту завершится.',
  },
]

const PREMIUM_BENEFITS = [
  {
    icon: Sparkles,
    title: 'Рекомендации без лимитов',
    text: 'Лента подстраивается под интересы: больше сигнала, меньше информационного шума.',
  },
  {
    icon: TrendUp,
    title: 'Эксклюзивные подборки',
    text: 'Ручные дайджесты по темам, регионам и источникам — только для Premium.',
  },
  {
    icon: Shield,
    title: 'Ноль рекламы',
    text: 'Чистый интерфейс и полный доступ к экспорту, истории и приоритетной поддержке.',
  },
]

function formatHeroPrice(plan, period) {
  const amount = formatMoney(plan?.price?.[period] ?? 0)
  return `${amount} ₽/${period === BILLING_PERIODS.year ? 'год' : 'месяц'}`
}

function daysLeft(expiresAt) {
  if (!expiresAt) return 0
  const diff = new Date(expiresAt).getTime() - Date.now()
  return Number.isFinite(diff) ? Math.max(0, Math.ceil(diff / 86_400_000)) : 0
}

function BillingToggle({ period, onChange, savings }) {
  return (
    <div className="billing-toggle" role="group" aria-label="Период оплаты">
      <button
        type="button"
        aria-pressed={period === BILLING_PERIODS.month}
        onClick={() => onChange(BILLING_PERIODS.month)}
      >
        Месяц
      </button>
      <button
        type="button"
        aria-pressed={period === BILLING_PERIODS.year}
        onClick={() => onChange(BILLING_PERIODS.year)}
      >
        Год {savings.percent > 0 && <span className="billing-toggle__save">−{savings.percent}%</span>}
      </button>
    </div>
  )
}

function LegalBlock() {
  return (
    <section id="legal" className="premium-section premium-section--legal" aria-labelledby="premium-legal-title">
      <div className="container-page">
        <div className="premium-section__head premium-section__head--stack">
          <div>
            <p className="tech-acid">legal://documents</p>
            <h2 id="premium-legal-title" className="premium-section__title font-display font-bold uppercase tracking-tight">
              Правовая информация
            </h2>
            <p className="premium-section__description">
              Коротко и без мелкого шрифта: что вы оплачиваете и как вернуть деньги.
            </p>
          </div>
        </div>

        <div className="premium-legal-grid">
          <article className="premium-legal-card" aria-labelledby="premium-offer-title">
            <p className="tech-acid">offer://terms</p>
            <h3 id="premium-offer-title" className="font-display font-bold uppercase tracking-tight">Оферта</h3>
            <p>
              Оформляя Premium, вы соглашаетесь с{' '}
              <Link to="/terms" className="link-brut">пользовательским соглашением</Link> и{' '}
              <Link to="/legal" className="link-brut">правовой информацией</Link>. Подписка активируется сразу
              после подтверждения оплаты и действует выбранный период.
            </p>
            <p>
              Стоимость и состав тарифа указаны на этой странице до подтверждения. Автопродление можно отключить на странице подписки.
            </p>
          </article>

          <article id="refund" className="premium-legal-card" aria-labelledby="premium-refund-title">
            <p className="tech-acid">refund://policy</p>
            <h3 id="premium-refund-title" className="font-display font-bold uppercase tracking-tight">Возврат</h3>
            <p>
              Запросить возврат можно в течение <strong>14 дней</strong> после оплаты, если вы не пользовались
              расширенными функциями. Напишите на{' '}
              <a
                href="mailto:support@pulsenews.local"
                className="text-acid underline underline-offset-4 [overflow-wrap:anywhere] hover:text-ink hover:decoration-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-acid"
              >
                support@pulsenews.local
              </a> с email
              аккаунта и датой платежа.
            </p>
            <p>
               Это демонстрационные условия: реальных платежей и возвратов в учебной версии нет.
               При подключении платёжного сервиса возврат выполняется на ту же карту в срок до 10 рабочих дней.
            </p>
          </article>
        </div>

        <p className="premium-legal-note">
          <Lock className="mr-1.5 inline h-3.5 w-3.5" aria-hidden="true" />
          Здесь используется локальный имитатор платежей. Все суммы в рублях, списаний с карты нет.
        </p>
      </div>
    </section>
  )
}

function FaqBlock({ plans }) {
  const monthly = getPlan('monthly', plans)
  const annual = getPlan('annual', plans)
  return (
    <section id="faq" className="premium-section premium-section--alt" aria-labelledby="premium-faq-title">
      <div className="container-page">
        <div className="premium-section__head premium-section__head--stack">
          <div>
            <p className="tech-acid">faq://premium</p>
            <h2 id="premium-faq-title" className="premium-section__title font-display font-bold uppercase tracking-tight">
              Частые вопросы
            </h2>
            <p className="premium-section__description">
              Ответы на всё, что обычно спрашивают перед оплатой.
            </p>
          </div>
        </div>

        <div className="faq-list">
          {FAQ_ITEMS.map((item, index) => (
            <details key={item.id} className="faq-item">
              <summary>
                <span className="faq-item__index">{String(index + 1).padStart(2, '0')}</span>
                <span className="faq-item__question">{item.question}</span>
                <span className="faq-item__marker" aria-hidden="true" />
              </summary>
              <div className="faq-item__answer">
                <p>{item.id === 'charge'
                  ? `В учебной версии деньги не списываются. Месячный тариф — ${formatPrice(monthly, 'month')}, годовой — ${formatMoney(annual.price.year)} ₽ одним платежом. Его месячный эквивалент — ${formatMoney(annual.price.month)} ₽; к оплате показывается полная стоимость года.`
                  : item.answer}</p>
              </div>
            </details>
          ))}
        </div>
      </div>
    </section>
  )
}

function CompareBlock() {
  // Тарифы загружаются после первого прохода ScrollToTop.
  const sectionRef = useRef(null)
  useEffect(() => {
    if (window.location.hash === '#compare') sectionRef.current?.scrollIntoView()
  }, [])

  return (
    <section ref={sectionRef} id="compare" className="premium-section scroll-mt-24" aria-labelledby="premium-compare-title">
      <div className="container-page">
        <div className="premium-section__head premium-section__head--stack">
          <div>
            <p className="tech-acid">matrix://free_vs_premium</p>
            <h2 id="premium-compare-title" className="premium-section__title font-display font-bold uppercase tracking-tight">
              Free vs Premium
            </h2>
            <p className="premium-section__description">
              Сравните возможности и выберите подходящий режим чтения.
            </p>
          </div>
        </div>
        <FeatureCompare />
      </div>
    </section>
  )
}

function BenefitsBlock() {
  return (
    <section className="premium-section premium-section--alt" aria-labelledby="premium-benefits-title">
      <div className="container-page">
        <div className="premium-section__head premium-section__head--stack">
          <div>
            <p className="tech-acid">premium://benefits</p>
            <h2 id="premium-benefits-title" className="premium-section__title font-display font-bold uppercase tracking-tight">
              Что даёт Premium
            </h2>
          </div>
        </div>
        <div className="premium-benefits">
          {PREMIUM_BENEFITS.map((benefit) => {
            const Icon = benefit.icon
            return (
              <article key={benefit.title} className="premium-benefit">
                <Icon className="premium-benefit__icon h-5 w-5" aria-hidden="true" />
                <h3 className="font-display font-bold uppercase tracking-tight">{benefit.title}</h3>
                <p>{benefit.text}</p>
              </article>
            )
          })}
        </div>
      </div>
    </section>
  )
}

function Extras({ plans = LOCAL_PLANS }) {
  return (
    <>
      <CompareBlock />
      <BenefitsBlock />
      <FaqBlock plans={plans} />
      <LegalBlock />
    </>
  )
}

function ActiveSubscription({ subscription, plans, onCancel, user }) {
  const [cancelError, setCancelError] = useState('')
  const [canceling, setCanceling] = useState(false)
  async function cancel() {
    setCanceling(true)
    try {
      onCancel(await cancelSubscription(user))
    } catch (err) {
      setCancelError(err.message)
    } finally {
      setCanceling(false)
    }
  }
  const plan = getPlan(subscription.plan_id)
  const left = daysLeft(subscription.expires_at)
  const statusLabel = subscription.status === 'expired' ? 'Истекла' : 'Активна'

  return (
    <div className="premium-page premium-page--active">
      <section className="container-page premium-active" aria-labelledby="active-subscription-title">
        <div className="premium-active__head">
          <div>
            <p className="tech-acid">subscription://active</p>
            <h1 id="active-subscription-title" className="premium-active__title font-display font-bold uppercase tracking-tight">
              <span className="glitch" data-text="Ваша подписка активна">
                Ваша подписка активна
              </span>
            </h1>
            <p className="premium-active__description">
              Повторная покупка не нужна. Сведения о подписке доступны в личном кабинете.
            </p>
          </div>
          <span className="premium-status-badge">
            <span className="premium-status-badge__dot" aria-hidden="true" /> {statusLabel}
          </span>
        </div>

        <div className="premium-active__grid">
          <article className="premium-active-card">
            <div className="premium-active-card__top">
              <span className="tech-acid">plan://current</span>
              <span className="badge-brand">Premium</span>
            </div>
            <h2 className="font-display font-bold uppercase tracking-tight">{subscription.plan_name || plan.name}</h2>
            <p className="premium-active-card__price">{formatSubscriptionPrice(subscription)}</p>

            <dl className="premium-active-details">
              <div>
                <dt>Статус</dt>
                <dd>
                  <span className="text-acid">{statusLabel}</span>
                </dd>
              </div>
              <div>
                <dt>Период</dt>
                <dd>{subscription.period ? (subscription.period === 'year' ? 'Годовой' : 'Месячный') : 'Не указан'}</dd>
              </div>
              <div>
                <dt>Начало</dt>
                <dd>{formatDate(subscription.started_at, false) || '—'}</dd>
              </div>
              <div>
                <dt>Действует до</dt>
                <dd className="font-semibold text-ink">
                  <Calendar className="mr-1 inline h-3.5 w-3.5" aria-hidden="true" />
                  {formatDate(subscription.expires_at, false) || 'Не указано'}
                </dd>
              </div>
              <div>
                <dt>Автопродление</dt>
                <dd>{subscription.auto_renew ? 'Включено' : 'Выключено'}</dd>
              </div>
            </dl>

            {subscription.status === 'active' && subscription.expires_at && (
              <div className="premium-active-progress">
                <div className="premium-active-progress__labels">
                  <span>доступ активен</span>
                  <span>{left} дн.</span>
                </div>
                <div className="premium-active-progress__track" aria-hidden="true">
                  <span style={{ width: `${Math.max(6, Math.min(100, (left / (subscription.period === 'year' ? 365 : 30)) * 100))}%` }} />
                </div>
              </div>
            )}

            {cancelError && <p role="alert">{cancelError}</p>}
            <div className="premium-active-card__actions">
              {subscription.auto_renew && <button type="button" className="btn btn-secondary" disabled={canceling} onClick={cancel}>
                Отключить автопродление
              </button>}
              <Link to="/profile" className="btn btn-primary">
                Перейти в личный кабинет <span aria-hidden="true">→</span>
              </Link>
              <Link to="/" className="btn btn-secondary">
                Вернуться в ленту
              </Link>
            </div>

          </article>

          <aside className="premium-active-features" aria-labelledby="active-features-title">
            <p className="tech-acid">benefits://included</p>
            <h2 id="active-features-title" className="font-display font-bold uppercase tracking-tight">Возможности тарифа</h2>
            <ul>
              {(subscription.features || plan.features).map((feature) => (
                <li key={feature}>
                  <Check className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{feature}</span>
                </li>
              ))}
            </ul>
            <div className="premium-active-help">
              <p className="tech">нужна помощь?</p>
              <a href="mailto:support@pulsenews.local" className="link-brut">
                support@pulsenews.local
              </a>
            </div>
          </aside>
        </div>
      </section>

      <Extras plans={plans} />
    </div>
  )
}

export default function PremiumPage() {
  const { user, loading: authLoading } = useAuth()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()

  const requestedPlan = searchParams.get('plan')
  const initialPlanId = ['monthly', 'annual'].includes(requestedPlan)
    ? requestedPlan
    : planIdForPeriod(searchParams.get('period'))
  const initialPeriod = getBillingPeriod(getPlan(initialPlanId))

  const [plans, setPlans] = useState(LOCAL_PLANS)
  const [period, setPeriod] = useState(initialPeriod)
  const [selectedPlanId, setSelectedPlanId] = useState(initialPlanId)
  const [subscription, setSubscription] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [paymentOpen, setPaymentOpen] = useState(false)
  const [paymentPlan, setPaymentPlan] = useState(null)
  const [paymentPeriod, setPaymentPeriod] = useState(BILLING_PERIODS.month)
  const [success, setSuccess] = useState(false)
  const loadAttemptRef = useRef(0)
  const checkoutHandledRef = useRef(false)
  const successTitleRef = useRef(null)

  const simulate =
    searchParams.get('payment') === 'declined' || searchParams.get('payment') === 'timeout'
      ? searchParams.get('payment')
      : ''

  const loadData = useCallback(async () => {
    if (authLoading) return
    const attempt = ++loadAttemptRef.current
    setLoading(true)
    setError('')
    setSuccess(false)
    setPaymentOpen(false)
    try {
      const [nextPlans, nextSubscription] = await Promise.all([
        fetchPlans(),
        fetchMySubscription(user),
      ])
      if (attempt !== loadAttemptRef.current) return
      setPlans(nextPlans?.length ? nextPlans : LOCAL_PLANS)
      setSubscription(nextSubscription)
    } catch (err) {
      if (attempt === loadAttemptRef.current) setError(err?.message || 'Не удалось загрузить данные о подписке.')
    } finally {
      if (attempt === loadAttemptRef.current) setLoading(false)
    }
  }, [user, authLoading])

  useEffect(() => {
    loadData()
    return () => { loadAttemptRef.current += 1 }
  }, [loadData])

  useEffect(() => {
    setSelectedPlanId(initialPlanId)
    setPeriod(initialPeriod)
  }, [initialPlanId, initialPeriod])

  const selectedPlan = useMemo(
    () => plans.find((plan) => plan.id === selectedPlanId) || getPlan(selectedPlanId),
    [plans, selectedPlanId],
  )

  const isCurrentUser = Boolean(user && String(subscription?.user_id) === String(user.id))
  const isActive = isCurrentUser && ['active', 'canceled'].includes(subscription?.status)
  const catalogError = plans.find((plan) => plan.catalog_error)?.catalog_error
  const savings = getAnnualSavings(plans)
  const resumeCheckout = searchParams.get('checkout') === '1'

  // Возврат после входа: восстанавливаем выбранный тариф и продолжаем оплату.
  useEffect(() => {
    if (loading || authLoading || error || catalogError || !user || !resumeCheckout || checkoutHandledRef.current) return
    checkoutHandledRef.current = true
    const checkout = takeRememberedCheckout()
    const params = new URLSearchParams(searchParams)
    params.delete('checkout')
    setSearchParams(params, { replace: true })
    if (isActive) return
    const planId = ['monthly', 'annual'].includes(requestedPlan) ? requestedPlan : checkout?.planId
    if (!planId) return
    const plan = getPlan(planId, plans)
    const billingPeriod = getBillingPeriod(plan)
    setSelectedPlanId(plan.id)
    setPeriod(billingPeriod)
    setPaymentPlan(plan)
    setPaymentPeriod(billingPeriod)
    setPaymentOpen(true)
  }, [loading, authLoading, error, catalogError, user, isActive, plans, requestedPlan, resumeCheckout, searchParams, setSearchParams])

  useEffect(() => {
    if (success && isCurrentUser) successTitleRef.current?.focus()
  }, [success, isCurrentUser])

  const rememberSelectionInUrl = (planId, billingPeriod) => {
    const params = new URLSearchParams(searchParams)
    params.set('plan', planId)
    params.set('period', billingPeriod)
    params.delete('checkout')
    setSearchParams(params, { replace: true })
  }

  const changePeriod = (nextPeriod) => {
    setPeriod(nextPeriod)
    setSelectedPlanId(planIdForPeriod(nextPeriod))
    rememberSelectionInUrl(planIdForPeriod(nextPeriod), nextPeriod)
  }

  const selectPlan = (plan) => {
    if (plan.id === 'free') return
    setSelectedPlanId(plan.id)
    setPeriod(getBillingPeriod(plan))
    rememberSelectionInUrl(plan.id, getBillingPeriod(plan))
  }

  const startPurchase = (planArg) => {
    if (catalogError) return
    const plan = planArg || selectedPlan
    if (!plan || plan.id === 'free') {
      takeRememberedCheckout()
      navigate(user ? '/' : '/auth?next=%2F')
      return
    }

    const targetPeriod = getBillingPeriod(plan)
    setSelectedPlanId(plan.id)
    setPeriod(targetPeriod)

    if (!user) {
      rememberCheckout({ planId: plan.id, period: targetPeriod })
      const params = new URLSearchParams({ plan: plan.id, period: targetPeriod, checkout: '1' })
      if (simulate) params.set('payment', simulate)
      const next = `/premium?${params}`
      navigate(`/auth?next=${encodeURIComponent(next)}`)
      return
    }

    rememberSelectionInUrl(plan.id, targetPeriod)
    setPaymentPlan(plan)
    setPaymentPeriod(targetPeriod)
    setPaymentOpen(true)
  }

  const handlePaymentSuccess = (nextSubscription) => {
    if (!user || String(nextSubscription.user_id) !== String(user.id)) return
    setPaymentOpen(false)
    setPaymentPlan(null)
    setSubscription(nextSubscription)
    setSuccess(true)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  if (loading || authLoading) {
    return (
      <div className="container-page premium-page premium-state" aria-busy="true" aria-live="polite">
        <div className="premium-spinner" aria-hidden="true" />
        <p className="premium-state__title">Загружаем тарифы и статус подписки…</p>
        <div className="premium-state__skeletons" aria-hidden="true">
          <span className="skeleton" />
          <span className="skeleton" />
          <span className="skeleton" />
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="container-page premium-page premium-state" role="alert">
        <p className="tech-acid">state://error</p>
        <h1 className="premium-state__title font-display font-bold uppercase tracking-tight">Не удалось открыть страницу Premium</h1>
        <p className="premium-state__text">{error}</p>
        <div className="premium-state__actions">
          <button type="button" className="btn btn-primary" onClick={loadData}>
            Повторить загрузку
          </button>
          <Link to="/" className="btn btn-secondary">
            На главную
          </Link>
        </div>
      </div>
    )
  }

  if (success && subscription && isCurrentUser) {
    const plan = getPlan(subscription.plan_id)
    return (
      <div className="container-page premium-page premium-page--success">
        <section className="premium-success" role="status" aria-live="polite">
          <div className="premium-success__icon" aria-hidden="true">
            <CheckCircle className="h-10 w-10" />
          </div>
          <p className="tech-acid">payment://success</p>
          <h1 ref={successTitleRef} tabIndex={-1} className="font-display font-bold uppercase tracking-tight">Оплата прошла успешно</h1>
          <p className="premium-success__lead">
            Подписка Premium активирована. Подтверждение получено от сервиса подписок.
          </p>

          <dl className="premium-success__details">
            <div>
              <dt>Тариф</dt>
              <dd>{subscription.plan_name || plan.name}</dd>
            </div>
            <div>
              <dt>Стоимость</dt>
              <dd>{formatSubscriptionPrice(subscription)}</dd>
            </div>
            <div>
              <dt>Действует до</dt>
              <dd>{formatDate(subscription.expires_at, false)}</dd>
            </div>
            <div>
              <dt>Статус</dt>
              <dd className="text-acid">Активна</dd>
            </div>
          </dl>

          <div className="premium-success__actions">
            <Link to="/profile" className="btn btn-primary">
              Перейти в личный кабинет <span aria-hidden="true">→</span>
            </Link>
            <Link to="/" className="btn btn-secondary">
              Вернуться в ленту
            </Link>
          </div>

          <p className="premium-demo-note premium-demo-note--muted">
            Проверить дату следующего продления можно на странице подписки.
          </p>
        </section>
      </div>
    )
  }

  if (isActive) {
    return <ActiveSubscription subscription={subscription} plans={plans} onCancel={setSubscription} user={user} />
  }

  const heroPlan = selectedPlanId === 'free' ? getPlan('monthly', plans) : selectedPlan
  const expiredSubscription = isCurrentUser && subscription?.status === 'expired' ? subscription : null

  return (
    <div className="premium-page">
      <section className="premium-hero relative overflow-hidden" aria-labelledby="premium-hero-title">
        <div className="dither absolute inset-0 opacity-40 pointer-events-none" aria-hidden="true" />
        <span className="tech absolute bottom-4 right-4 hidden select-none md:block" aria-hidden="true">
          signal://premium /// dither_7px
        </span>
        <div className="container-page relative">
          {catalogError && (
            <div className="premium-alert premium-alert--warn" role="alert">
              <p>{catalogError}</p>
              <button type="button" className="btn btn-secondary mt-3" onClick={loadData}>Повторить загрузку тарифов</button>
            </div>
          )}
          {expiredSubscription && (
            <div className="premium-alert premium-alert--warn" role="status">
              <strong>EXPIRED://</strong> Подписка {expiredSubscription.plan_name || 'Premium'} истекла{' '}
              {formatDate(expiredSubscription.expires_at, false)}. Продлите её, чтобы вернуть расширенные функции.
            </div>
          )}

          <h1 id="premium-hero-title" className="premium-hero__title font-display font-bold uppercase tracking-tight text-center">
            <span
              className="glitch block"
              data-text="Откройте новые возможности"
            >
              Откройте новые возможности
            </span>
            <span className="text-outline mt-2 block">
              в потреблении информации
            </span>
          </h1>
          <div className="premium-hero__rule" aria-hidden="true" />

          <div
            className="premium-hero-card"
          >
            <img
              src={premiumHero}
              alt=""
              aria-hidden="true"
              className="premium-hero-card__art"
              width="735"
              height="1103"
              decoding="async"
            />
            <h2 className="premium-hero-card__title font-display font-bold uppercase tracking-tight">
              <span className="glitch block" data-text="Премиум подписка">
                Премиум подписка
              </span>
            </h2>
            <div className="premium-hero-card__body">
              <ul className="premium-hero-card__features" aria-label="Что входит в премиум-подписку">
                {HERO_FEATURES.map((feature) => (
                  <li key={feature}>
                    <span aria-hidden="true" className="premium-hero-card__bullet">•</span>
                    <span>{feature}</span>
                  </li>
                ))}
              </ul>
            </div>
            <p className="premium-hero-card__price" aria-live="polite">
              {formatHeroPrice(heroPlan, period)}
            </p>
          </div>

          <div className="premium-hero__cta">
            <button
              type="button"
              className="premium-main-cta"
              disabled={Boolean(catalogError)}
              onClick={() => startPurchase(heroPlan)}
              aria-label={`Поддержать проект — оформить премиум-подписку: ${heroPlan.name}, ${formatPrice(heroPlan, period)}`}
            >
              Поддержать проект
            </button>
            <p className="premium-hero__cta-note">
              {heroPlan.name} · {formatPrice(heroPlan, period)}
              {!user && ' · после входа вернётесь к выбранному тарифу'}
            </p>
          </div>
        </div>
      </section>

      <section id="plans" className="premium-section premium-plans" aria-labelledby="premium-plans-title">
        <div className="container-page">
          <div className="premium-section__head">
            <div>
              <p className="tech-acid">tariffs://choose</p>
              <h2 id="premium-plans-title" className="premium-section__title font-display font-bold uppercase tracking-tight">
                Выберите подписку
              </h2>
              <p className="premium-section__description">
                Free остаётся бесплатным навсегда. Premium можно оплатить помесячно или сразу за год.
              </p>
            </div>
            <BillingToggle period={period} onChange={changePeriod} savings={savings} />
          </div>

          <div className="pricing-grid">
            {plans.map((plan) => (
              <PricingCard
                key={plan.id}
                plan={plan}
                period={period}
                selected={plan.id === selectedPlanId}
                recommended={plan.id === 'annual'}
                disabled={Boolean(catalogError)}
                onSelect={plan.id === 'free' ? null : selectPlan}
                onPurchase={startPurchase}
              />
            ))}
          </div>

          <p className="premium-secure-note">
            <Lock className="h-4 w-4" aria-hidden="true" />
            Оплата включает автоматическое продление на выбранный период. Его можно отключить в любой момент.
          </p>
        </div>
      </section>

      <Extras plans={plans} />

      {!isActive && (
        <div className="premium-sticky-cta">
          <div className="premium-sticky-cta__info">
            <span className="premium-sticky-cta__label">Premium · {heroPlan.name}</span>
            <strong>{formatPrice(heroPlan, period)}</strong>
          </div>
          <button type="button" className="btn btn-primary" disabled={Boolean(catalogError)} onClick={() => startPurchase(heroPlan)}>
            Оформить <span aria-hidden="true">→</span>
          </button>
        </div>
      )}

      <PaymentModal
        open={paymentOpen}
        plan={paymentPlan}
        period={paymentPeriod}
        simulate={simulate}
        onClose={() => setPaymentOpen(false)}
        onSuccess={handlePaymentSuccess}
      />
    </div>
  )
}
