const placements = {
  top: { label: 'Верхний баннер', size: '970 × 90', style: 'max-w-[970px] h-[90px]' },
  side: { label: 'Боковой баннер', size: '300 × 250', style: 'max-w-[300px] h-[250px]' },
  bottom: { label: 'Нижний баннер', size: '728 × 90', style: 'max-w-[728px] h-[90px]' },
}

export default function AdSlot({ position, children }) {
  const { label, size, style } = placements[position]
  return (
    <aside
      data-ad-slot={position}
      aria-label={`Реклама. ${label}`}
      className={`relative mx-auto flex w-full items-center justify-center overflow-hidden border border-line2 bg-panel2 ${style}`}
    >
      {children ?? (
        <>
          <div className="dither pointer-events-none absolute inset-0 opacity-20" />
          <span className="absolute left-2 top-1 font-mono text-[10px] text-acid">AD // {position.toUpperCase()}</span>
          <div className="relative text-center">
            <p className="font-display text-lg font-bold uppercase tracking-tight text-ink">Место для рекламы</p>
            <p className="font-mono text-[11px] text-fog">{size}</p>
          </div>
        </>
      )}
    </aside>
  )
}
