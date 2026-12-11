import { api, ApiError, getAccessToken, getStoredUser } from '../lib/api'

const PENDING_CHECKOUT_KEY = 'pn_premium_checkout'
const REQUEST_TIMEOUT = 12_000

const PREMIUM_FEATURES = [
  'Более глубокий и расширенный поиск по фильтрам',
  'Рекомендации без ограничений',
  'Эксклюзивные подборки и дайджесты',
  'Отсутствие рекламы',
  'Экспорт закладок в CSV и JSON',
  'Приоритетная поддержка',
]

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
  { id: 'feed', label: 'Персональная лента', free: 'Базовая', premium: 'Расширенная' },
  { id: 'search', label: 'Поиск по фильтрам', free: 'Стандартный', premium: 'Глубокий, без оговорок' },
  { id: 'recommendations', label: 'Рекомендации', free: 'Ограниченно', premium: 'Без ограничений' },
  { id: 'collections', label: 'Эксклюзивные подборки', free: false, premium: true },
  { id: 'ads', label: 'Реклама', free: 'Показывается', premium: 'Отключена' },
  { id: 'history', label: 'История чтения', free: '7 дней', premium: 'Без ограничений' },
  { id: 'export', label: 'Экспорт CSV / JSON', free: false, premium: true },
  { id: 'summary', label: 'ИИ-саммари', free: '5 в день', premium: 'Без лимита' },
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
      throw new ApiError('Сервис подписок не ответил вовремя. Повторите загрузку статуса.', 504)
    }
    throw error
  } finally {
    window.clearTimeout(timer)
  }
}

function normalizeSubscription(remote, user) {
  return {
    ...remote, user_id: user.id, source: 'api', plan_id: remote.plan.id,
    plan_name: remote.plan.name, features: remote.plan.features,
    price: remote.plan.price / 100, period: remote.plan.period,
  }
}

export async function fetchPlans() {
  const catalog = await request('/subscriptions/plans')
  return LOCAL_PLANS.map((plan) => {
    if (plan.id === 'free') return plan
    const item = catalog.find((row) => row.id === plan.id)
    if (!item || item.currency !== 'RUB' || item.price <= 0 || item.period !== plan.billing_period) {
      throw new ApiError('Не удалось загрузить цену тарифа.', 502)
    }
    const amount = item.price / 100
    const month = item.period === 'year' ? amount / 12 : amount
    return { ...plan, name: item.name, features: item.features, price: { month, year: month * 12 } }
  })
}

export async function createSubscription({ planId, paymentMethodToken, idempotencyKey }) {
  const user = getStoredUser()
  if (!user || !getAccessToken()) throw new ApiError('Требуется вход в аккаунт.', 401)
  const response = await request('/subscriptions', {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: { plan_id: planId, payment_method_token: paymentMethodToken },
  })
  if (response.status === 'pending') {
    throw new ApiError('Платёж ожидает подтверждения. Проверьте статус перед повторной оплатой.', 202, response)
  }
  return normalizeSubscription(response, user)
}

export async function fetchMySubscription(user = getStoredUser()) {
  if (!user || !getAccessToken()) return null
  const subscription = await request('/subscriptions/me?allow_missing=true')
  return subscription === null ? null : normalizeSubscription(subscription, user)
}

export async function cancelSubscription() {
  return normalizeSubscription(await request('/subscriptions/me', { method: 'DELETE' }), getStoredUser())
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
