import { useEffect, useState } from 'react'
import { Check, Close, Copy, Share } from './Icons'

export default function ShareModal({ news, onClose }) {
  const [copied, setCopied] = useState(false)
  const url = `${window.location.origin}/news/${news.id}`

  useEffect(() => {
    const onKey = (event) => {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
    }
  }, [onClose])

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url)
    } catch {
      const input = document.createElement('input')
      input.value = url
      document.body.appendChild(input)
      input.select()
      document.execCommand('copy')
      input.remove()
    }
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  const links = [
    {
      name: 'Telegram',
      href: `https://t.me/share/url?url=${encodeURIComponent(url)}&text=${encodeURIComponent(news.title)}`,
    },
    {
      name: 'ВКонтакте',
      href: `https://vk.com/share.php?url=${encodeURIComponent(url)}&title=${encodeURIComponent(news.title)}`,
    },
    {
      name: 'WhatsApp',
      href: `https://api.whatsapp.com/send?text=${encodeURIComponent(news.title + ' ' + url)}`,
    },
    {
      name: 'X (Twitter)',
      href: `https://twitter.com/intent/tweet?url=${encodeURIComponent(url)}&text=${encodeURIComponent(news.title)}`,
    },
  ]

  return (
    <div className="fixed inset-0 z-[100] flex items-end justify-center bg-black/85 p-4 sm:items-center">
      <div className="terminal w-full max-w-md animate-fade-up">
        <div className="terminal-head">
          <span className="flex items-center gap-2">
            <Share className="h-3.5 w-3.5 text-acid" />
            <span className="terminal-title">share://module</span>
          </span>
          <button
            type="button"
            onClick={onClose}
            className="border border-line2 p-1 text-dim transition hover:border-danger hover:text-danger"
            aria-label="Закрыть"
          >
            <Close className="h-4 w-4" />
          </button>
        </div>

        <div className="p-5">
          <p className="tech mb-2">payload:</p>
          <p className="line-clamp-2 font-mono text-xs font-semibold leading-6 text-ink">{news.title}</p>

          <div className="mt-5 grid grid-cols-2 gap-2">
            {links.map((link) => (
              <a
                key={link.name}
                href={link.href}
                target="_blank"
                rel="noreferrer"
                className="border border-line2 px-3 py-3 text-center font-mono text-xs font-semibold uppercase tracking-wider text-fog transition hover:-translate-y-0.5 hover:border-acid hover:text-acid hover:shadow-brut-sm"
              >
                <span aria-hidden="true">[</span> {link.name} <span aria-hidden="true">]</span>
              </a>
            ))}
          </div>

          <div className="mt-5">
            <p className="tech mb-2">direct_link:</p>
            <div className="flex items-stretch gap-0 border border-line2 bg-panel2">
              <span className="grid place-items-center border-r border-line2 px-2 text-acid" aria-hidden="true">▚</span>
              <input readOnly value={url} className="min-w-0 flex-1 bg-transparent px-2 py-2 font-mono text-[11px] text-fog outline-none" />
              <button type="button" onClick={copy} className="btn-secondary border-0 border-l border-line2">
                {copied ? <Check className="h-4 w-4 text-acid" /> : <Copy className="h-4 w-4" />}
                {copied ? 'Скопировано' : 'Копировать'}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
