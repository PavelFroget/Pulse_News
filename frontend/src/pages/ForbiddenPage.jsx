import { Link } from 'react-router-dom'
import { Lock } from '../components/Icons'

const ASCII_SKULL = String.raw`
                 ▄▄▄▄▄▄▄▄▄▄
              ▄██▀        ▀██▄
             ██   ◢██  ██◣   ██
             ██   ◢██  ██◣   ██
             ██       ██       ██
              ▀██▄  ▀▀▀▀▀▀  ▄██▀
                ▀▀█▄▄▄▄▄▄▄█▀▀
                  ██▀▀▀▀██
                access_denied
`

export default function ForbiddenPage() {
  return (
    <div className="container-page py-20">
      <div className="mx-auto max-w-lg text-center">
        <pre className="ascii mx-auto inline-block text-[11px] text-acid/80 select-none" aria-hidden="true">{ASCII_SKULL}</pre>
        <p className="glitch mt-4 font-display text-8xl font-bold leading-none text-outline" data-text="403">403</p>
        <p className="tech mt-2">err://permission_denied</p>
        <h1 className="mt-4 font-display text-3xl font-bold uppercase tracking-tight text-ink">Доступ запрещён</h1>
        <p className="mt-3 font-mono text-xs leading-6 text-fog">
          <span className="text-acid" aria-hidden="true">&gt;&gt;</span> для этого раздела нужны права
          администратора или соответствующий тариф. Вернитесь в ленту или войдите под другой учётной записью.
        </p>
        <div className="mt-7 flex justify-center gap-3">
          <Link to="/" className="btn-primary"><Lock className="h-4 w-4" /> В ленту</Link>
          <Link to="/profile" className="btn-secondary">Мой профиль</Link>
        </div>
      </div>
    </div>
  )
}
