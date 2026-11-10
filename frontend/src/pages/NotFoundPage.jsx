import { Link } from 'react-router-dom'

const ASCII_GHOST = String.raw`
              ▄▄▄▄▄▄▄▄▄▄▄
            ▄█▀          ▀█▄
           ██  ◢██    ██◣  ██
           ██   ▀▀      ▀▀  ██
          ▄██    ▀▄▄▄▄▄▀    ██▄
          ██▄▄▄▄▄▄▄▄▄▄▄▄▄▄██
          ██ ▀ ▀ ▀ ▀ ▀ ▀ ▀ ██
           ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀
           page_not_found_404
`

export default function NotFoundPage() {
  return (
    <div className="container-page py-20">
      <div className="mx-auto max-w-lg text-center">
        <pre className="ascii mx-auto inline-block text-[11px] text-acid/80 select-none" aria-hidden="true">{ASCII_GHOST}</pre>
        <p className="glitch mt-4 font-display text-8xl font-bold leading-none text-outline" data-text="404">404</p>
        <p className="tech mt-2">err://route_not_found</p>
        <h1 className="mt-4 font-display text-3xl font-bold uppercase tracking-tight text-ink">Страница не найдена</h1>
        <p className="mt-3 font-mono text-xs leading-6 text-fog">
          <span className="text-acid" aria-hidden="true">&gt;&gt;</span> возможно, ссылка устарела или материал
          был удалён. Попробуйте вернуться в ленту новостей.
        </p>
        <Link to="/" className="btn-primary mt-7">Вернуться на главную</Link>
      </div>
    </div>
  )
}
