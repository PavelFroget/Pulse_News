const CHANNEL_NAME = 'pulsenews:live'
const EVENT_NAME = 'pn:live-change'

export const LIVE_REFRESH_INTERVAL_MS = 10000

let channel = null
let channelInitialized = false

function getChannel() {
  if (channelInitialized) return channel
  channelInitialized = true
  if (typeof BroadcastChannel === 'undefined') return null
  try {
    channel = new BroadcastChannel(CHANNEL_NAME)
  } catch {
    channel = null
  }
  return channel
}

export function publishLiveChange(change) {
  const detail = { ...change, ts: Date.now() }
  if (typeof window !== 'undefined' && typeof window.dispatchEvent === 'function') {
    try {
      const event = new CustomEvent(EVENT_NAME, { detail })
      window.dispatchEvent(event)
    } catch {
      // Same-tab notification is best-effort; the pages still refresh on timer/focus.
    }
  }
  const currentChannel = getChannel()
  if (currentChannel) {
    try {
      currentChannel.postMessage(detail)
    } catch {
      // Cross-tab notification is best-effort; polling covers missed events.
    }
  }
}

export function subscribeLiveChanges(handler) {
  if (typeof handler !== 'function' || typeof window === 'undefined') return () => {}
  const onLocalEvent = (event) => handler(event?.detail || {})
  const onChannelMessage = (event) => handler(event?.data || {})
  window.addEventListener(EVENT_NAME, onLocalEvent)
  const currentChannel = getChannel()
  if (currentChannel) currentChannel.addEventListener('message', onChannelMessage)
  return () => {
    window.removeEventListener(EVENT_NAME, onLocalEvent)
    if (currentChannel) currentChannel.removeEventListener('message', onChannelMessage)
  }
}

export function announceBookmarkChange(newsId, bookmarked) {
  publishLiveChange({ type: 'bookmark', newsId, bookmarked: Boolean(bookmarked) })
}

export function announceNewsChange() {
  publishLiveChange({ type: 'news' })
}

/**
 * Calls `refresh` on a timer while the page is visible, right after the tab
 * becomes visible/focused again and when the browser reconnects. The timer is
 * paused for hidden tabs so background tabs do not poll the API.
 */
export function bindAutoRefresh(
  refresh,
  { intervalMs = LIVE_REFRESH_INTERVAL_MS, enabled = true, minGapMs = 1000 } = {},
) {
  if (!enabled || typeof refresh !== 'function' || typeof window === 'undefined') return () => {}

  const hasDocument = typeof document !== 'undefined'
  const isVisible = () => !hasDocument || document.visibilityState !== 'hidden'
  let timer = null
  let stopped = false
  let lastRunAt = 0

  const run = () => {
    if (stopped || !isVisible()) return
    const now = Date.now()
    if (lastRunAt && now - lastRunAt < minGapMs) return
    lastRunAt = now
    refresh()
  }

  const stopTimer = () => {
    if (timer !== null) {
      clearInterval(timer)
      timer = null
    }
  }

  const startTimer = () => {
    if (stopped || timer !== null || !isVisible()) return
    timer = setInterval(run, intervalMs)
  }

  const onVisibilityChange = () => {
    if (isVisible()) {
      run()
      startTimer()
    } else {
      stopTimer()
    }
  }

  const onFocus = () => {
    run()
    startTimer()
  }

  const onOnline = () => {
    run()
  }

  startTimer()
  if (hasDocument) document.addEventListener('visibilitychange', onVisibilityChange)
  window.addEventListener('focus', onFocus)
  window.addEventListener('online', onOnline)

  return () => {
    stopped = true
    stopTimer()
    if (hasDocument) document.removeEventListener('visibilitychange', onVisibilityChange)
    window.removeEventListener('focus', onFocus)
    window.removeEventListener('online', onOnline)
  }
}
