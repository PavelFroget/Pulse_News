import assert from 'node:assert/strict'
import { fileURLToPath, pathToFileURL } from 'node:url'

class FakeTarget {
  constructor() {
    this.listeners = new Map()
  }

  addEventListener(type, handler) {
    const list = this.listeners.get(type) || []
    list.push(handler)
    this.listeners.set(type, list)
  }

  removeEventListener(type, handler) {
    const list = this.listeners.get(type) || []
    this.listeners.set(type, list.filter((item) => item !== handler))
  }

  dispatchEvent(event) {
    for (const handler of [...(this.listeners.get(event.type) || [])]) handler(event)
    return true
  }
}

const fakeWindow = new FakeTarget()
const fakeDocument = new FakeTarget()
fakeDocument.visibilityState = 'visible'
globalThis.window = fakeWindow
globalThis.document = fakeDocument

if (typeof globalThis.CustomEvent === 'undefined') {
  globalThis.CustomEvent = class CustomEvent {
    constructor(type, init = {}) {
      this.type = type
      this.detail = init.detail
    }
  }
}

const liveSyncUrl = pathToFileURL(
  fileURLToPath(new URL('../../frontend/src/lib/liveSync.js', import.meta.url)),
).href
const {
  announceBookmarkChange,
  announceNewsChange,
  bindAutoRefresh,
  publishLiveChange,
  subscribeLiveChanges,
} = await import(liveSyncUrl)

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

// Same-tab notifications are synchronous and carry the change payload.
const localChanges = []
const unsubscribeLocal = subscribeLiveChanges((change) => localChanges.push(change))
announceBookmarkChange(42, true)
assert.equal(localChanges.length, 1)
assert.equal(localChanges[0].type, 'bookmark')
assert.equal(localChanges[0].newsId, 42)
assert.equal(localChanges[0].bookmarked, true)
announceNewsChange()
assert.equal(localChanges.length, 2)
assert.equal(localChanges[1].type, 'news')
unsubscribeLocal()
publishLiveChange({ type: 'news' })
assert.equal(localChanges.length, 2)

// Cross-tab notifications use BroadcastChannel (simulated by a second tab).
assert.equal(typeof BroadcastChannel, 'function')
const otherTab = new BroadcastChannel('pulsenews:live')
const crossTabChanges = []
const unsubscribeCrossTab = subscribeLiveChanges((change) => crossTabChanges.push(change))
otherTab.postMessage({ type: 'bookmark', newsId: 99, bookmarked: false })
for (let i = 0; i < 40 && crossTabChanges.length === 0; i += 1) await sleep(10)
assert.equal(crossTabChanges.length, 1)
assert.equal(crossTabChanges[0].newsId, 99)
assert.equal(crossTabChanges[0].bookmarked, false)
unsubscribeCrossTab()

// Announcements from this tab reach other tabs and are not duplicated locally.
const crossTabInbox = []
otherTab.addEventListener('message', (event) => crossTabInbox.push(event.data))
const localAfterAnnounce = []
const unsubscribeLocal2 = subscribeLiveChanges((change) => localAfterAnnounce.push(change))
announceBookmarkChange(7, false)
for (let i = 0; i < 40 && crossTabInbox.length === 0; i += 1) await sleep(10)
await sleep(20)
assert.equal(crossTabInbox.length, 1)
assert.equal(crossTabInbox[0].type, 'bookmark')
assert.equal(crossTabInbox[0].newsId, 7)
assert.equal(crossTabInbox[0].bookmarked, false)
assert.equal(localAfterAnnounce.length, 1)
unsubscribeLocal2()
otherTab.close()

// Auto-refresh: timer while visible, pause while hidden, immediate refresh on return/focus/online.
let now = 1_000_000
const originalNow = Date.now
Date.now = () => now

let timers = new Map()
let nextTimerId = 1
const originalSetInterval = globalThis.setInterval
const originalClearInterval = globalThis.clearInterval
globalThis.setInterval = (fn, ms) => {
  const id = nextTimerId
  nextTimerId += 1
  timers.set(id, { fn, ms })
  return id
}
globalThis.clearInterval = (id) => timers.delete(id)

let refreshCount = 0
const stop = bindAutoRefresh(() => {
  refreshCount += 1
}, { intervalMs: 5000, minGapMs: 1000 })

assert.equal(timers.size, 1)
assert.equal([...timers.values()][0].ms, 5000)

const tick = () => {
  for (const timer of [...timers.values()]) timer.fn()
}

now += 5000
tick()
assert.equal(refreshCount, 1)

fakeDocument.visibilityState = 'hidden'
fakeDocument.dispatchEvent({ type: 'visibilitychange' })
assert.equal(timers.size, 0)
now += 5000
tick()
assert.equal(refreshCount, 1)

fakeDocument.visibilityState = 'visible'
now += 5000
fakeDocument.dispatchEvent({ type: 'visibilitychange' })
assert.equal(refreshCount, 2)
assert.equal(timers.size, 1)

// focus fires together with visibilitychange in browsers; throttle one duplicate call.
now += 10
fakeWindow.dispatchEvent({ type: 'focus' })
assert.equal(refreshCount, 2)

now += 1500
fakeWindow.dispatchEvent({ type: 'focus' })
assert.equal(refreshCount, 3)

now += 1500
fakeWindow.dispatchEvent({ type: 'online' })
assert.equal(refreshCount, 4)

stop()
assert.equal(timers.size, 0)
now += 1500
fakeWindow.dispatchEvent({ type: 'focus' })
assert.equal(refreshCount, 4)

const disabledStop = bindAutoRefresh(() => {
  refreshCount += 1
}, { enabled: false })
assert.equal(timers.size, 0)
disabledStop()

globalThis.setInterval = originalSetInterval
globalThis.clearInterval = originalClearInterval
Date.now = originalNow

console.log('PASS live sync: cross-tab events, visibility pause and focus refresh')
process.exit(0)
