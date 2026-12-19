import { useEffect, useRef } from 'react'
import { bindAutoRefresh, LIVE_REFRESH_INTERVAL_MS } from './liveSync'

export function useAutoRefresh(
  refresh,
  { intervalMs = LIVE_REFRESH_INTERVAL_MS, enabled = true } = {},
) {
  const refreshRef = useRef(refresh)
  refreshRef.current = refresh

  useEffect(
    () => bindAutoRefresh(() => refreshRef.current?.(), { intervalMs, enabled }),
    [enabled, intervalMs],
  )
}
