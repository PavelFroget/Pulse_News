import { Check, Close } from './Icons'
import { COMPARISON_ROWS } from '../api/subscriptions'

function Value({ value, premium = false }) {
  if (value === true) {
    return (
      <span className={`compare-value ${premium ? 'is-premium' : ''}`}>
        <Check className="h-4 w-4" aria-hidden="true" />
        <span className="sr-only">Доступно</span>
      </span>
    )
  }
  if (value === false) {
    return (
      <span className="compare-value is-empty">
        <Close className="h-4 w-4" aria-hidden="true" />
        <span className="sr-only">Недоступно</span>
      </span>
    )
  }
  return <span className={`compare-value ${premium ? 'is-premium' : ''}`}>{value}</span>
}

export default function FeatureCompare() {
  return (
    <div className="compare-wrap" tabIndex={0} role="region" aria-label="Сравнение Free и Premium">
      <table className="compare-table">
        <caption className="sr-only">
          Сравнение возможностей бесплатного тарифа Free и премиум-подписки Premium
        </caption>
        <thead>
          <tr>
            <th scope="col">Возможность</th>
            <th scope="col" className="font-display font-bold uppercase tracking-tight">Free</th>
            <th scope="col" className="is-premium font-display font-bold uppercase tracking-tight">
              Premium
            </th>
          </tr>
        </thead>
        <tbody>
          {COMPARISON_ROWS.map((row) => (
            <tr key={row.id}>
              <th scope="row">{row.label}</th>
              <td>
                <Value value={row.free} />
              </td>
              <td className="is-premium">
                <Value value={row.premium} premium />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
