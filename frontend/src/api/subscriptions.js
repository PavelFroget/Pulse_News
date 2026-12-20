import { api, ApiError, getAccessToken } from '../lib/api'

const PENDING_CHECKOUT_KEY = 'pn_premium_checkout'
const REQUEST_TIMEOUT = 12_000

const PREMIUM_FEATURES = [
  '50 ИИ-саммари в день',
  'Рекомендации без ограничений',
  'Отсутствие рекламы',
  'Экспорт закладок в CSV и JSON',
  'Приоритетная поддержка',
]

// Existing catalogs may still contain obsolete benefits or unreadable seed data.
function visibleBenefits(features, fallback) {
  if (!Array.isArray(features)) return fallback
  const visible = features.filter((text) =>
    typeof text === 'string' && !/\?{3}|поиск.*фильтр|эксклюзивные подборки|ручные дайджесты/i.test(text))
  return visible.length ? visible : fallback
}

const FREE_FEATURES = [
  'Базовая лента новостей',
  'Поиск и стандартные фильтры',
  'Закладки и история за 7 дней',
  '5 ИИ-саммари в день',
]

export const BILLING_PERIODS = {
  month: 'month',
  year: 'year',
}

export const LOCAL_PLANS = [
  {
    id: 'free',
    code: 'FREE',
    name: 'Free',
    billing_period: null,
    tagline: 'Базовый доступ к сигналу',
    description: 'Чтобы попробовать сервис и остаться в курсе главного.',
    badge: null,
    price: { month: 0, year: 0 },
    suffix: { month: 'навсегда', year: 'навсегда' },
    note: { month: 'без карты и обязательств', year: 'без карты и обязательств' },
    features: FREE_FEATURES,
    cta: 'Остаться на Free',
  },
  {
    id: 'monthly',
    code: 'MONTHLY',
    name: 'Monthly',
    billing_period: BILLING_PERIODS.month,
    tagline: 'Premium без обязательств',
    description: 'Все расширенные функции, оплата каждый месяц.',
    badge: null,
    price: { month: 250, year: 3000 },
    suffix: { month: '₽/мес', year: '₽/год' },
    note: { month: 'списание раз в месяц', year: '12 × 250 ₽ без скидки' },
    features: PREMIUM_FEATURES,
    cta: 'Оформить',
  },
  {
    id: 'annual',
    code: 'ANNUAL',
    name: 'Annual',
    billing_period: BILLING_PERIODS.year,
    tagline: 'Premium на год',
    description: 'Лучшая цена: экономия 600 ₽ за год.',
    badge: 'Выгодно',
    price: { month: 200, year: 2400 },
    suffix: { month: '₽/мес', year: '₽/год' },
    note: { month: '200 ₽/мес при оплате 2 400 ₽ за год', year: 'экономия 20% · 600 ₽ за год' },
    features: [
      ...PREMIUM_FEATURES,
      'Фиксация цены на 12 месяцев',
    ],
    cta: 'Оформить',
  },
]

export const COMPARISON_ROWS = [
  { id: 'recommendations', label: 'Рекомендации', free: 'Ограниченно', premium: 'Без ограничений' },
  { id: 'ads', label: 'Реклама', free: 'Показывается', premium: 'Отключена' },
  { id: 'history', label: 'История чтения', free: '7 дней', premium: 'Без ограничений' },
  { id: 'export', label: 'Экспорт CSV / JSON', free: false, premium: true },
  { id: 'summary', label: 'ИИ-саммари', free: '5 в день', premium: '50 в день' },
  { id: 'support', label: 'Поддержка', free: 'Стандартная', premium: 'Приоритетная' },
]

export function getPlan(planId, plans = LOCAL_PLANS) {
  return plans.find((plan) => plan.id === planId) || plans.find((plan) => plan.id === 'monthly') || LOCAL_PLANS[1]
}

export function getBillingPeriod(plan) {
  return plan.id === 'annual' ? BILLING_PERIODS.year : BILLING_PERIODS.month
}

export function planIdForPeriod(period) {
  return period === BILLING_PERIODS.year ? 'annual' : 'monthly'
}

export function getAnnualSavings(plans = LOCAL_PLANS) {
  const monthly = getPlan('monthly', plans)
  const annual = getPlan('annual', plans)
  const total = monthly.price.month * 12
  const amount = Math.max(0, total - annual.price.year)
  return { amount, percent: total > 0 ? Math.round((amount / total) * 100) : 0 }
}

export function formatMoney(value) {
  return new Intl.NumberFormat('ru-RU').format(Number(value) || 0)
}

export function formatPrice(plan, period = BILLING_PERIODS.month) {
  const safePlan = plan || getPlan('monthly')
  if (safePlan.id === 'free') return '0 ₽'
  const safePeriod = period === BILLING_PERIODS.year ? 'year' : 'month'
  const amount = safePlan.price?.[safePeriod] ?? 0
  const suffix = safePlan.suffix?.[safePeriod] || (safePeriod === 'year' ? '₽/год' : '₽/мес')
  return `${formatMoney(amount)} ${suffix}`
}

export function formatSubscriptionPrice(subscription) {
  if (!subscription) return '—'
  if (subscription.source === 'role') return 'Доступ по роли Premium'
  if (subscription.price == null) return 'Цена не указана'
  return `${formatMoney(subscription.price)} ₽/${subscription.period === 'year' ? 'год' : 'мес'}`
}

async function request(path, options = {}) {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT)
  try {
    return await api(path, { ...options, signal: controller.signal })
  } catch (error) {
    if (controller.signal.aborted) {
      throw new ApiError('Сервис подписок не ответил вовремя. Повторите попытку.', 504)
    }
    throw error
  } finally {
    window.clearTimeout(timer)
  }
}

function withExpiration(subscription) {
  if (
    ['active', 'canceled', 'cancelled'].includes(subscription.status) &&
    subscription.expires_at &&
    Date.parse(subscription.expires_at) <= Date.now()
  ) {
    return { ...subscription, status: 'expired' }
  }
  return subscription
}

function normalizeRemoteSubscription(remote, { user = null, quotedPlan = null, period = null } = {}) {
  if (!remote || typeof remote !== 'object') {
    throw new ApiError('Сервис вернул некорректные данные подписки. Повторите загрузку.', 502)
  }
  const rawStatus = remote.status === 'cancelled' ? 'canceled' : remote.status
  if (!['active', 'expired', 'canceled', 'pending', 'inactive'].includes(rawStatus)) {
    throw new ApiError('Сервис вернул некорректный статус подписки. Повторите загрузку.', 502)
  }
  if (user?.id != null && remote.user_id != null && String(remote.user_id) !== String(user.id)) {
    throw new ApiError('Подписка не соответствует текущему аккаунту. Повторите загрузку.', 502)
  }

  const remotePlan = remote.plan && typeof remote.plan === 'object' ? remote.plan : null
  const planId = remote.plan_id || remote.planId || remotePlan?.id || quotedPlan?.id
  const plan = quotedPlan?.id === planId ? quotedPlan : getPlan(planId)
  const billingPeriod = remotePlan?.period === 'year' || remotePlan?.period === 'month'
    ? remotePlan.period
    : remote.period === 'year' || remote.period === 'month'
      ? remote.period
      : period === 'year' || period === 'month'
        ? period
        : getBillingPeriod(plan)

  let price = remote.price ?? remote.amount ?? plan.price?.[billingPeriod] ?? null
  if (remotePlan && remotePlan.price != null) {
    price = Number(remotePlan.price) / 100
  } else if (price != null) {
    price = Number(price)
  }

  const features = Array.isArray(remotePlan?.features)
    ? remotePlan.features
    : Array.isArray(remote.features)
      ? remote.features
      : plan.features

  return withExpiration({
    ...remote,
    id: remote.subscription_id || remote.id || null,
    subscription_id: remote.subscription_id || remote.id || null,
    user_id: user?.id ?? remote.user_id,
    plan_id: planId,
    plan_name: remotePlan?.name || remote.plan_name || remote.planName || plan.name,
    plan_code: remotePlan?.code || remote.plan_code || plan.code,
    period: billingPeriod,
    price,
    currency: remotePlan?.currency || remote.currency || 'RUB',
    status: rawStatus,
    started_at: remote.started_at || null,
    expires_at: remote.expires_at || null,
    auto_renew: remote.auto_renew === true,
    features: visibleBenefits(features, plan.features),
    source: 'api',
  })
}

export async function fetchPlans() {
  const response = await request('/subscriptions/plans')
  const catalog = Array.isArray(response) ? response : response?.plans
  if (!Array.isArray(catalog)) {
    throw new ApiError('Сервис вернул неполный каталог тарифов.', 502)
  }
  return LOCAL_PLANS.map((plan) => {
    if (plan.id === 'free') return plan
    const item = catalog.find((row) => row && [row.id, row.code, row.plan_id].some(
      (value) => String(value).toLowerCase() === plan.id,
    ))
    if (!item || item.currency !== 'RUB' || !(Number(item.price) > 0) || item.period !== plan.billing_period) {
      throw new ApiError('Не удалось загрузить цену тарифа.', 502)
    }
    const amount = Number(item.price) / 100
    const month = item.period === 'year' ? amount / 12 : amount
    return {
      ...plan,
      name: item.name || plan.name,
      features: visibleBenefits(item.features, plan.features),
      price: { month, year: month * 12 },
    }
  })
}

export async function createSubscription({
  planId,
  period,
  plan: quotedPlan,
  user,
  paymentMethodToken,
  idempotencyKey,
} = {}) {
  if (user?.id == null || !getAccessToken()) {
    throw new ApiError('Чтобы оформить подписку, войдите в аккаунт.', 401)
  }
  const knownPlan = LOCAL_PLANS.find((item) => item.id === planId)
  if (!knownPlan || knownPlan.id === 'free') {
    throw new ApiError('Выберите месячный или годовой тариф.', 400)
  }
  const plan = quotedPlan?.id === planId ? quotedPlan : knownPlan
  const billingPeriod = getBillingPeriod(plan)
  if (period && period !== billingPeriod) {
    throw new ApiError('Период оплаты не соответствует тарифу.', 400)
  }

  const options = {
    method: 'POST',
    body: {
      plan_id: plan.id,
      payment_method_token: paymentMethodToken || 'pm_demo',
    },
  }
  if (idempotencyKey) options.headers = { 'Idempotency-Key': idempotencyKey }
  else options.idempotency = true

  const response = await request('/subscriptions', options)
  if (response?.status === 'pending') {
    throw new ApiError('Платёж ожидает подтверждения. Проверьте статус перед повторной оплатой.', 202, response)
  }
  const payload = response && 'subscription' in response ? response.subscription : response
  return normalizeRemoteSubscription(payload, { user, quotedPlan: plan, period: billingPeriod })
}

export async function fetchMySubscription(user = null) {
  if (user?.id == null || !getAccessToken()) return null
  const response = await request('/subscriptions/me?allow_missing=true')
  const payload = response && 'subscription' in response ? response.subscription : response
  if (payload == null) return null
  return normalizeRemoteSubscription(payload, { user })
}

export async function cancelSubscription(user = null) {
  const response = await request('/subscriptions/me', { method: 'DELETE' })
  return normalizeRemoteSubscription(response, { user })
}

export function rememberCheckout({ planId, period }) {
  if (typeof window === 'undefined') return
  try {
    sessionStorage.setItem(
      PENDING_CHECKOUT_KEY,
      JSON.stringify({ planId, period, createdAt: Date.now() }),
    )
  } catch {
    // ignore
  }
}

export function takeRememberedCheckout() {
  if (typeof window === 'undefined') return null
  try {
    const raw = sessionStorage.getItem(PENDING_CHECKOUT_KEY)
    if (!raw) return null
    sessionStorage.removeItem(PENDING_CHECKOUT_KEY)
    const parsed = JSON.parse(raw)
    if (!['monthly', 'annual'].includes(parsed?.planId) || Date.now() - parsed.createdAt > 15 * 60_000) return null
    return {
      planId: parsed.planId,
      period: getBillingPeriod(getPlan(parsed.planId)),
    }
  } catch {
    return null
  }
}
