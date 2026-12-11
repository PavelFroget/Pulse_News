import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { api } from '../lib/api'
import { Sparkles } from './Icons'

export default function NewsSummary({ newsId }) {
  const { user } = useAuth()
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const summarize = async () => {
    setBusy(true)
    setError('')
    try {
      setResult(await api(`/news/${newsId}/summary`, { method: 'POST' }))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card mt-7 p-5" aria-labelledby="news-summary-title" aria-busy={busy}>
      <h2 id="news-summary-title" className="flex items-center gap-2 font-display text-lg font-bold uppercase">
        <Sparkles className="h-5 w-5 text-acid" /> Краткий пересказ
      </h2>
      {!user ? (
        <Link to={`/auth?next=${encodeURIComponent(`/news/${newsId}`)}`} className="btn-secondary btn-sm mt-3">
          Войти для пересказа
        </Link>
      ) : result ? (
        <div className="mt-3 space-y-2 font-mono text-xs leading-6 text-fog" role="status">
          <p>{result.summary}</p>
          <p className="tech">Осталось запросов на сегодня: {result.quota_left}</p>
        </div>
      ) : (
        <button type="button" className="btn-secondary btn-sm mt-3" onClick={summarize} disabled={busy}>
          {busy ? 'Готовим пересказ…' : 'Получить пересказ'}
        </button>
      )}
      {error && <p className="mt-3 font-mono text-xs text-danger" role="alert">{error}</p>}
    </section>
  )
}
