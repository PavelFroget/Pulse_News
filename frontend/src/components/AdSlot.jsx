const placements = {
  top: { label: 'Верхний баннер', size: 'Адаптивный · 100% ширины', style: 'min-h-[96px] sm:min-h-[120px]' },
  side: {
    label: 'Боковой баннер',
    size: 'Адаптивный · боковая панель',
    style: 'min-h-[140px] sm:min-h-[160px] min-[1600px]:min-h-[320px]',
  },
  bottom: { label: 'Нижний баннер', size: 'Адаптивный · 100% ширины', style: 'min-h-[96px] sm:min-h-[120px]' },
}

export default function AdSlot({ position, children }) {
  const { label, size, style } = placements[position]
  return (
    <aside
      data-ad-slot={position}
      aria-label={`Реклама. ${label}`}
      className={`relative flex w-full items-center justify-center overflow-hidden border border-line2 bg-panel2 px-4 pb-4 pt-7 sm:px-6 sm:py-5 ${style}`}
    >
      {children ?? (
        <>
          <div className="dither pointer-events-none absolute inset-0 opacity-20" />
          <span className="absolute left-3 top-2 font-mono text-[10px] uppercase tracking-[0.18em] text-acid">
            AD // {position.toUpperCase()}
          </span>
          <div className="relative text-center">
            <p className="font-display text-lg font-bold uppercase tracking-tight text-ink sm:text-xl">
              Место для рекламы
            </p>
            <p className="mt-1 font-mono text-xs text-fog">{size}</p>
          </div>
        </>
      )}
    </aside>
  )
}
