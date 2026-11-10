const ASCII_NULL = String.raw`
  ┌────────────────────────┐
  │  ░▒▓ NO DATA FOUND ▓▒░ │
  │                        │
  │       ▄▄▄▄▄▄▄▄        │
  │       █        █       │
  │       █  ▄  ▄  █       │
  │       █          █     │
  │       █  ▀▀▀▀▀  █      │
  │                        │
  └────────────────────────┘
`

export default function EmptyState({ title = 'Ничего не найдено', description, action }) {
  return (
    <div className="card flex flex-col items-center px-6 py-14 text-center">
      <pre className="ascii text-[11px] text-acid/80 select-none" aria-hidden="true">{ASCII_NULL}</pre>
      <p className="tech mt-4" aria-hidden="true">err://empty_response</p>
      <h3 className="glitch mt-2 font-display text-2xl font-bold uppercase tracking-tight text-ink" data-text={title}>
        {title}
      </h3>
      {description && <p className="mt-2 max-w-md font-mono text-xs leading-6 text-fog">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}
