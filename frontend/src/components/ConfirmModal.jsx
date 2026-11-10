import { useEffect } from 'react'

export default function ConfirmModal({
  isOpen,
  title = 'Вы уверены?',
  description = 'Это действие нельзя будет отменить.',
  confirmText = 'Да',
  cancelText = 'Нет',
  danger = false,
  onConfirm,
  onCancel,
}) {
  useEffect(() => {
    if (!isOpen) return
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onCancel?.()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [isOpen, onCancel])

  if (!isOpen) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-xs p-4"
      onClick={onCancel}
      role="dialog"
      aria-modal="true"
    >
      <div
        className="card w-full max-w-sm border-2 border-line2 bg-[#0B0B0B] p-6 shadow-brut"
        onClick={(e) => e.stopPropagation()}
      >
        <p className="tech-acid">sys://confirm</p>
        <h3 className="mt-2 font-display text-2xl font-bold uppercase tracking-tight text-ink">
          {title}
        </h3>
        {description && (
          <p className="mt-2 font-mono text-xs leading-5 text-fog">
            {description}
          </p>
        )}

        <div className="mt-6 flex items-center justify-end gap-3">
          <button
            type="button"
            onClick={onCancel}
            className="btn-secondary btn-sm flex-1"
          >
            {cancelText}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className={`btn-sm flex-1 ${danger ? 'btn-danger' : 'btn-primary'}`}
            autoFocus
          >
            {confirmText}
          </button>
        </div>
      </div>
    </div>
  )
}
