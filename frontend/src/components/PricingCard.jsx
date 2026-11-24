import { Check } from './Icons'
import { formatMoney, formatPrice, getBillingPeriod } from '../api/subscriptions'

export default function PricingCard({
  plan,
  period = 'month',
  selected = false,
  recommended = false,
  disabled = false,
  onPurchase,
  onSelect,
}) {
  const isFree = plan.id === 'free'
  const billingPeriod = getBillingPeriod(plan)
  const price = formatPrice(plan, period)
  const note = isFree
    ? 'Бесплатно навсегда · без карты'
    : plan.id === 'annual'
      ? `${formatMoney(plan.price.year)} ₽ одним платежом за год`
      : period === 'year'
        ? `12 платежей по ${formatMoney(plan.price.month)} ₽ · без годовой скидки`
        : 'Оплата за один месяц'
  const features = plan.features || []

  return (
    <article
      className={`pricing-card ${selected ? 'is-selected' : ''} ${recommended ? 'is-recommended' : ''}`}
      aria-labelledby={`plan-${plan.id}-title`}
    >
      <div className="pricing-card__top">
        <span className="pricing-card__code">{plan.code || plan.id}</span>
        {plan.badge && (
          <span className="pricing-card__badge" title="Самый выгодный тариф">
            {plan.badge}
          </span>
        )}
      </div>

      <h3 id={`plan-${plan.id}-title`} className="pricing-card__name font-display font-bold uppercase tracking-tight rgb-hover">
        {plan.name}
      </h3>
      <p className="pricing-card__tagline">{plan.tagline}</p>

      <div className="pricing-card__price-row">
        <span className="pricing-card__price font-display font-bold tracking-tight">{price}</span>
      </div>
      {note && <p className="pricing-card__note">{note}</p>}

      <ul className="pricing-card__features" aria-label={`Что входит в тариф ${plan.name}`}>
        {features.map((feature) => (
          <li key={feature}>
            <Check className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{feature}</span>
          </li>
        ))}
      </ul>

      {!isFree && (
        <p className="pricing-card__total">
          К оплате: <strong>{formatMoney(plan.price[billingPeriod])} ₽</strong>
          <span>{billingPeriod === 'year' ? ' за год' : ' за месяц'}</span>
        </p>
      )}

      <div className="pricing-card__actions">
        {onSelect && (
          <button
            type="button"
            onClick={() => onSelect(plan)}
            className="pricing-card__select"
            aria-pressed={selected}
            aria-label={`Выбрать тариф ${plan.name}`}
            disabled={disabled}
          >
            {selected ? '■ выбран' : '□ выбрать'}
          </button>
        )}
        <button
          type="button"
          onClick={() => onPurchase(plan)}
          disabled={disabled}
          className={`btn ${recommended || selected ? 'btn-primary' : 'btn-secondary'} w-full`}
          aria-label={isFree ? plan.cta : `Оформить тариф ${plan.name}: ${formatPrice(plan, billingPeriod)}`}
        >
          {plan.cta}
          <span aria-hidden="true">→</span>
        </button>
      </div>
    </article>
  )
}
