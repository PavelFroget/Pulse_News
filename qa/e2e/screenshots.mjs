import { chromium } from '@playwright/test'

const base = process.env.BASE_URL || 'http://127.0.0.1:5173'
const browser = await chromium.launch({ channel: 'msedge' })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, locale: 'ru-RU' })

await page.goto(base, { waitUntil: 'networkidle' })
await page.screenshot({ path: '../../info/screenshots/home.png', fullPage: true })

await page.getByRole('link', { name: 'Читать материал' }).click()
await page.getByRole('heading', { level: 1 }).waitFor({ state: 'visible' })
await page.waitForTimeout(600)
await page.screenshot({ path: '../../info/screenshots/news-detail.png', fullPage: true })

await page.setViewportSize({ width: 390, height: 844 })
await page.goto(base, { waitUntil: 'networkidle' })
await page.waitForTimeout(500)
await page.screenshot({ path: '../../info/screenshots/home-mobile.png', fullPage: true })
await page.setViewportSize({ width: 1440, height: 1000 })

await page.goto(`${base}/auth`, { waitUntil: 'networkidle' })
await page.screenshot({ path: '../../info/screenshots/auth.png', fullPage: true })

await page.getByRole('button', { name: 'Админ', exact: true }).click()
await page.waitForURL('**/')
await page.goto(`${base}/admin`, { waitUntil: 'networkidle' })
await page.screenshot({ path: '../../info/screenshots/admin.png', fullPage: true })

await browser.close()
console.log('screenshots saved')