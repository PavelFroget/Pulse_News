import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { fetchMySubscription, formatSubscriptionPrice } from '../api/subscriptions'
import { useAuth } from '../context/AuthContext'
import { formatDate } from '../lib/api'

export default function SubscriptionSummary() {
  const { user } = useAuth()
  const [subscription, setSubscription] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    setSubscription(null)
    fetchMySubscription(user)
      .then((value) => { if (!cancelled) setSubscription(value) })
      .catch((err) => { if (!cancelled) setError(err.message) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [user, attempt])

  const active = subscription?.status === 'active' && String(subscription.user_id) === String(user?.id)

  return (
    <section className="card premium-profile-summary mt-6 p-6" aria-labelledby="profile-subscription-title">
      <p className="tech-acid">subscription://profile</p>
      <h2 id="profile-subscription-title" className="mt-2 font-display text-2xl font-bold uppercase text-ink">
        Ваша подписка
      </h2>
      {loading ? (
        <p className="mt-4 font-mono text-xs text-fog" role="status">Загружаем статус…</p>
      ) : error ? (
        <div className="mt-4 font-mono text-xs text-fog">
          <p role="alert">{error}</p>
          <button type="button" className="btn-secondary mt-3" onClick={() => setAttempt((value) => value + 1)}>Повторить загрузку</button>
        </div>
      ) : (
        <div className="mt-4 space-y-3 font-mono text-xs text-fog">
          <p><strong className="text-ink">{active ? subscription.plan_name : 'Free'}</strong> · {active ? 'Активна' : 'Бесплатный доступ'}</p>
          {active && (
            <>
              <p>{formatSubscriptionPrice(subscription)}</p>
              {subscription.expires_at && <p>Действует до: {formatDate(subscription.expires_at, false)}</p>}
              {subscription.source === 'local' && <p>Демо-подписка в этом браузере. Серверные права не меняются.</p>}
            </>
          )}
        </div>
      )}
      <Link to="/premium" className="btn-secondary mt-5 w-full">
        {active ? 'Открыть подписку' : 'Выбрать Premium'} <span aria-hidden="true">→</span>
      </Link>
    </section>
  )
}
