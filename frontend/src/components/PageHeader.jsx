export default function PageHeader({ eyebrow, title, description, actions }) {
  return (
    <div className="relative flex-col gap-5 border-b-2 border-line2 pb-6 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && (
          <p className="tech-acid mb-2">
            <span aria-hidden="true">[</span>{eyebrow}<span aria-hidden="true">]</span>
          </p>
        )}
        <h1
          className="glitch rgb-hover font-display text-4xl font-bold uppercase leading-[0.95] tracking-tight text-ink sm:text-5xl"
          data-text={title}
        >
          {title}
        </h1>
        {description && (
          <p className="mt-3 max-w-2xl font-mono text-xs leading-6 text-fog">{description}</p>
        )}
      </div>
      {actions && <div className="mt-4 flex flex-wrap items-center gap-2 sm:mt-0">{actions}</div>}
      <span className="tech pointer-events-none absolute -top-3 right-0 hidden select-none sm:block" aria-hidden="true">
        {"────-,-'─{@"}
      </span>
    </div>
  )
}
