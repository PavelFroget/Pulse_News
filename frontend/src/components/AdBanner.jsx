import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { Sparkles } from './Icons'

export default function AdBanner({ className = '' }) {
  const { hasRole, user } = useAuth()
  const [closed, setClosed] = useState(false)
  const isPremiumOrAdmin = hasRole('premium', 'admin')

  // Hide ads entirely for Premium / Admin
  if (isPremiumOrAdmin || closed) return null

  return (
    <div
      className={`relative overflow-hidden border border-line2 bg-panel2 p-4 sm:p-5 ${className}`}
      role="complementary"
      aria-label="Рекламный блок"
    >
      <div className="dither absolute inset-0 opacity-20 pointer-events-none" />

      <div className="relative flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 border border-dim/40 bg-panel px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-dim">
            AD // СПОНСОР
          </span>
          <div>
            <p className="font-display text-base font-bold uppercase tracking-tight text-ink sm:text-lg">
              PulseNews <span className="text-acid">Pro Edition</span> — читайте без задержек и шума
            </p>
            <p className="mt-0.5 font-mono text-[11px] text-fog">
              50 ИИ-выжимок в день, экспорт данных в CSV/JSON и полное отключение рекламы.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Link
            to={user ? '/profile' : '/auth'}
            className="btn-secondary btn-sm whitespace-nowrap text-[11px]"
          >
            <Sparkles className="h-3.5 w-3.5 text-acid" />
            Отключить рекламу
          </Link>
          <button
            type="button"
            onClick={() => setClosed(true)}
            className="border border-line2 px-2 py-1.5 font-mono text-[11px] text-dim hover:border-danger hover:text-danger"
            aria-label="Закрыть рекламный баннер"
            title="Закрыть"
          >
            ✕
          </button>
        </div>
      </div>
    </div>
  )
}
