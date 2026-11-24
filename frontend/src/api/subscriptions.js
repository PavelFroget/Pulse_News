import { api, ApiError, getAccessToken, getStoredUser } from '../lib/api'

/**
 * API-клиент подписок.
 *
 * Бэкенд MVP пока не содержит платёжного модуля, поэтому клиент умеет
 * работать в двух режимах:
 *   1. если endpoint доступен — используется реальный ответ API;
 *   2. если endpoint отсутствует (404/405/501) —
 *      включается локальный demo-режим, чтобы страница оставалась
 *      работоспособной в учебном проекте.
 *
 * Сетевой сбой при оплате НЕ превращается в успешную демо-покупку.
 * Демо-подписка не меняет серверную роль и не списывает деньги.
 * Публичный контракт: fetchPlans / createSubscription / fetchMySubscription.
 */

const checkoutKey = (user) => `pn_subscription_${user.id}`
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

function isEndpointMissing(error) {
  return [404, 405, 501].includes(error?.status)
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

function addPeriod(date, period) {
  const next = new Date(date)
  const day = next.getDate()
  next.setDate(1)
  if (period === BILLING_PERIODS.year) next.setFullYear(next.getFullYear() + 1)
  else next.setMonth(next.getMonth() + 1)
  // 31 января → последний день февраля, а не март.
  const lastDay = new Date(next.getFullYear(), next.getMonth() + 1, 0).getDate()
  next.setDate(Math.min(day, lastDay))
  return next
}

function buildSubscription(user, plan) {
  const period = getBillingPeriod(plan)
  const startedAt = new Date()
  return {
    id: `sub_${Date.now()}`,
    user_id: user.id,
    plan_id: plan.id,
    plan_name: plan.name,
    plan_code: plan.code,
    status: 'active',
    period,
    price: plan.price[period],
    currency: 'RUB',
    started_at: startedAt.toISOString(),
    expires_at: addPeriod(startedAt, period).toISOString(),
    auto_renew: false,
    features: plan.features,
    source: 'local',
    demo: true,
  }
}

function withExpiration(subscription) {
  if (subscription.status === 'active' && subscription.expires_at && Date.parse(subscription.expires_at) <= Date.now()) {
    return { ...subscription, status: 'expired' }
  }
  return subscription
}

function readLocalSubscription(user) {
  if (user?.id == null) return null
  try {
    const parsed = JSON.parse(localStorage.getItem(checkoutKey(user)) || 'null')
    if (!['monthly', 'annual'].includes(parsed?.plan_id)) return null
    if (parsed.user_id != null && String(parsed.user_id) !== String(user.id)) return null
    if (!Number.isFinite(Date.parse(parsed.expires_at))) return null
    return withExpiration({ ...parsed, user_id: user.id, source: 'local', demo: true })
  } catch {
    return null
  }
}

function persistLocalSubscription(user, subscription) {
  if (typeof window === 'undefined') return
  try {
    localStorage.setItem(checkoutKey(user), JSON.stringify(subscription))
  } catch {
    // localStorage may be unavailable (private mode) — страница продолжит работать
  }
}

function rolePremiumSubscription(user) {
  if (user?.role?.name !== 'premium') return null
  // Роль даёт Premium-доступ, но не сообщает тариф, дату или факт оплаты.
  return {
    id: `role_${user.id}`,
    user_id: user.id,
    plan_id: null,
    plan_name: 'Premium',
    status: 'active',
    period: null,
    price: null,
    started_at: null,
    expires_at: null,
    auto_renew: false,
    features: PREMIUM_FEATURES,
    source: 'role',
    demo: true,
  }
}

function normalizeRemoteSubscription(remote, user, quotedPlan) {
  if (!remote || typeof remote !== 'object' || !['active', 'expired', 'cancelled', 'pending', 'inactive'].includes(remote.status)) {
    throw new ApiError('Сервис вернул некорректный статус подписки. Повторите загрузку.', 502)
  }
  if (remote.user_id != null && String(remote.user_id) !== String(user.id)) {
    throw new ApiError('Подписка не соответствует текущему аккаунту. Повторите загрузку.', 502)
  }
  const plan = quotedPlan || getPlan(remote.plan_id || remote.planId)
  const period = remote.period === 'year' || remote.period === 'month' ? remote.period : getBillingPeriod(plan)
  return withExpiration({
    ...remote,
    user_id: user.id,
    plan_id: remote.plan_id || remote.planId || plan.id,
    plan_name: remote.plan_name || remote.planName || plan.name,
    period,
    price: remote.price ?? remote.amount ?? plan.price[period],
    started_at: remote.started_at || null,
    expires_at: remote.expires_at || null,
    auto_renew: remote.auto_renew === true,
    features: Array.isArray(remote.features) ? remote.features : plan.features,
    source: 'api',
  })
}

/**
 * Список тарифов. Если API недоступен, возвращает локальный каталог.
 */
export async function fetchPlans() {
  try {
    const response = await request('/subscriptions/plans')
    const list = Array.isArray(response) ? response : response?.plans
    const findRemote = (planId) => Array.isArray(list) && list.find((item) =>
      item && [item.id, item.code, item.plan_id].some((value) => String(value).toLowerCase() === planId),
    )
    if (findRemote('monthly') && findRemote('annual')) {
      // Оставляем локальную структуру (она гарантирует единый UI),
      // но подхватываем серверные цены, если они пришли.
      return LOCAL_PLANS.map((plan) => {
        const remote = findRemote(plan.id)
        if (plan.id === 'free') return plan
        const remoteMonth = remote.price?.month ?? remote.price_month ?? remote.priceMonthly
        const remoteYear = remote.price?.year ?? remote.price_year ?? remote.priceYear
        // Это эквиваленты, а не разные суммы к списанию за один тариф.
        const month = plan.id === 'annual'
          ? Number(remoteYear ?? (Number(remoteMonth ?? plan.price.month) * 12)) / 12
          : Number(remoteMonth ?? (Number(remoteYear ?? plan.price.year) / 12))
        const year = month * 12
        if (!Number.isFinite(month) || month <= 0) {
          throw new ApiError('Сервис вернул некорректные цены тарифов.', 502)
        }
        return {
          ...plan,
          name: remote.name || plan.name,
          price: {
            month,
            year,
          },
        }
      })
    }
    throw new ApiError('Сервис вернул неполный каталог тарифов.', 502)
  } catch (error) {
    if (!isEndpointMissing(error)) {
      // Страница видна даже офлайн, но оформление с неподтверждённой ценой блокируется.
      return LOCAL_PLANS.map((plan) => ({
        ...plan,
        catalog_error: 'Не удалось загрузить актуальные тарифы. Показаны демо-цены; оформление временно недоступно.',
      }))
    }
  }
  return LOCAL_PLANS
}

/**
 * Оформление подписки. В demo-режиме сохраняет подписку в localStorage.
 */
export async function createSubscription({ planId, period, plan: quotedPlan } = {}) {
  const user = getStoredUser()
  if (user?.id == null || !getAccessToken()) {
    throw new ApiError('Чтобы оформить подписку, войдите в аккаунт.', 401)
  }

  const knownPlan = LOCAL_PLANS.find((item) => item.id === planId)
  if (!knownPlan || knownPlan.id === 'free') {
    throw new ApiError('Выберите месячный или годовой тариф.', 400)
  }
  const plan = quotedPlan?.id === planId ? quotedPlan : knownPlan
  const billingPeriod = getBillingPeriod(plan)
  if (period && period !== billingPeriod) throw new ApiError('Период оплаты не соответствует тарифу.', 400)
  if (readLocalSubscription(user)?.status === 'active' || user.role?.name === 'premium') {
    throw new ApiError('Подписка уже активна. Повторная покупка не нужна.', 409)
  }

  try {
    const response = await request('/subscriptions', {
      method: 'POST',
      body: {
        plan_id: plan.id,
        period: billingPeriod,
        payment_method: 'demo_card',
      },
    })
    const remote = response && 'subscription' in response ? response.subscription : response
    const subscription = normalizeRemoteSubscription(remote, user, plan)
    if (subscription.status !== 'active') {
      throw new ApiError('Оплата пока не подтверждена. Проверьте текущий статус подписки.', 409)
    }
    return subscription
  } catch (error) {
    if (!isEndpointMissing(error)) throw error
  }

  // Demo-режим: небольшая задержка, чтобы состояния loading были заметны.
  await new Promise((resolve) => {
    window.setTimeout(resolve, 700)
  })
  if (String(getStoredUser()?.id) !== String(user.id) || !getAccessToken()) {
    throw new ApiError('Сессия изменилась. Войдите в аккаунт и повторите оформление.', 401)
  }
  if (readLocalSubscription(user)?.status === 'active') {
    throw new ApiError('Подписка уже активна. Повторная покупка не нужна.', 409)
  }
  const subscription = buildSubscription(user, plan)
  persistLocalSubscription(user, subscription)
  return subscription
}

/**
 * Текущая подписка пользователя. Для demo-аккаунта premium возвращает
 * активный план, даже если платёжного API в бэкенде ещё нет.
 */
export async function fetchMySubscription(user = getStoredUser()) {
  if (user?.id == null || !getAccessToken()) return null

  const local = readLocalSubscription(user)

  try {
    const response = await request('/subscriptions/me')
    const payload = response && 'subscription' in response ? response.subscription : response
    if (payload == null) return rolePremiumSubscription(user)
    return normalizeRemoteSubscription(payload, user)
  } catch (error) {
    if (!isEndpointMissing(error)) throw error
  }

  if (local?.status === 'active') return local
  const roleSubscription = rolePremiumSubscription(user)
  if (roleSubscription) return roleSubscription
  return local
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
