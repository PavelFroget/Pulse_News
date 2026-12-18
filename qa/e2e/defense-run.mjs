import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from '@playwright/test'

const args = process.argv.slice(2)
const outIndex = args.indexOf('--out')
const defaultOutDir = fileURLToPath(new URL('../../info/defense-day', import.meta.url))
const outDir = path.resolve(outIndex >= 0 ? args[outIndex + 1] : defaultOutDir)
const base = (process.env.BASE_URL || 'http://127.0.0.1:5173').replace(/\/$/, '')
const screenshotsDir = path.join(outDir, 'screenshots')
const videoDir = path.join(outDir, '.video-tmp')
fs.rmSync(videoDir, { recursive: true, force: true })
fs.rmSync(screenshotsDir, { recursive: true, force: true })
fs.mkdirSync(screenshotsDir, { recursive: true })
fs.mkdirSync(videoDir, { recursive: true })

const startedAt = new Date()
const steps = []
const responses5xx = []
const pageErrors = []
const shots = []
const accounts = []

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || 'msedge', headless: true })
const context = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
  locale: 'ru-RU',
  recordVideo: { dir: videoDir, size: { width: 1280, height: 800 } },
})
const page = await context.newPage()
const video = page.video()

page.on('pageerror', (error) => pageErrors.push(String(error)))
page.on('response', (response) => {
  if (response.status() >= 500) responses5xx.push(`${response.status()} ${response.request().method()} ${response.url()}`)
})

async function shot(name, fullPage = false) {
  const file = path.join(screenshotsDir, name)
  await page.screenshot({ path: file, fullPage })
  shots.push(`screenshots/${name}`)
}

async function step(name, fn) {
  const started = Date.now()
  try {
    await fn()
    steps.push({ name, status: 'passed', duration_ms: Date.now() - started })
    console.log(`PASS ${name}`)
  } catch (error) {
    steps.push({ name, status: 'failed', duration_ms: Date.now() - started, error: String(error) })
    try {
      await shot(`failure-${steps.length}.png`)
    } catch {
      // ignore screenshot errors
    }
    throw error
  }
}

const DEV_ACCOUNTS = {
  'user@pulsenews.local': process.env.SEED_USER_PASSWORD || 'PnUser!7Kx9mQ2v',
  'premium@pulsenews.local': process.env.SEED_PREMIUM_PASSWORD || 'PnPremium!4Rt8wZ3n',
  'admin@pulsenews.local': process.env.SEED_ADMIN_PASSWORD || 'PnAdmin!6Hs2yL9c',
}

async function formLogin(email) {
  const password = DEV_ACCOUNTS[email]
  if (!password) throw new Error(`Нет тестового пароля для ${email}`)
  await page.goto(`${base}/auth`, { waitUntil: 'domcontentloaded' })
  await page.locator('input[type="email"]').fill(email)
  await page.locator('#auth-password').fill(password)
  await page.getByRole('button', { name: 'Войти в аккаунт', exact: true }).click()
  await page.waitForURL((url) => url.pathname === '/', { timeout: 20000 })
  await page.getByRole('button', { name: new RegExp(escapeRegExp(email)) }).first().waitFor({ state: 'visible', timeout: 15000 })
  await page.locator('article').first().waitFor({ state: 'visible', timeout: 15000 })
}

async function logout(email) {
  await page.getByRole('button', { name: new RegExp(escapeRegExp(email)) }).first().click()
  await page.getByRole('button', { name: /Выйти/ }).first().click()
  await page.getByRole('link', { name: /Войти/ }).first().waitFor({ state: 'visible', timeout: 15000 })
}

let failure = null
try {
  await step('Гость: главная страница, hero, вкладки, лента и фильтры', async () => {
    await page.goto(`${base}/`, { waitUntil: 'domcontentloaded' })
    await page.getByRole('heading', { level: 1 }).waitFor({ state: 'visible', timeout: 20000 })
    const hero = await page.getByRole('heading', { level: 1 }).innerText()
    if (!/новости без шума/i.test(hero)) throw new Error(`Неожиданный hero: ${hero}`)
    await page.getByRole('button', { name: /Все новости/ }).waitFor({ state: 'visible' })
    await page.getByRole('button', { name: 'Рекомендации' }).waitFor({ state: 'visible' })
    await page.locator('article').first().waitFor({ state: 'visible', timeout: 15000 })
    const count = await page.locator('article').count()
    if (count <= 3) throw new Error(`Слишком мало карточек в ленте: ${count}`)
    await page.getByText('Фильтры ленты').waitFor({ state: 'visible' })
    await page.getByText('Фильтры ленты').scrollIntoViewIfNeeded()
    await page.waitForTimeout(500)
    await shot('01-home-guest.png')
  })

  await step('Гость: страница новости', async () => {
    await page.getByRole('link', { name: 'Читать материал' }).first().click()
    await page.waitForURL(/\/news\/\d+/, { timeout: 15000 })
    const heading = page.getByRole('heading', { level: 1 })
    await heading.waitFor({ state: 'visible', timeout: 15000 })
    const title = (await heading.innerText()).trim()
    if (!title) throw new Error('Пустой заголовок новости')
    await page.getByRole('link', { name: 'Первоисточник' }).first().waitFor({ state: 'visible', timeout: 15000 })
    await page.waitForTimeout(600)
    await shot('02-news-detail.png')
  })

  await step('Тестовый аккаунт «Пользователь»: вход, почта и роль видны', async () => {
    await formLogin('user@pulsenews.local')
    const navText = await page.getByRole('button', { name: /user@pulsenews\.local/ }).first().innerText()
    if (!/Пользователь/i.test(navText)) throw new Error(`Роль пользователя не отображается: ${navText}`)
    accounts.push({ role: 'user', email: 'user@pulsenews.local', login: 'passed' })
    await page.waitForTimeout(500)
    await shot('03-user-home.png')
  })

  await step('Пользователь: добавить новость в закладки', async () => {
    const responsePromise = page.waitForResponse(
      (response) => response.url().includes('/api/bookmarks') && response.request().method() === 'POST',
      { timeout: 15000 },
    )
    await page.getByRole('button', { name: 'Добавить в закладки' }).first().click()
    const response = await responsePromise
    if (!response.ok()) throw new Error(`POST /api/bookmarks → ${response.status()}`)
    await page.waitForTimeout(400)
  })

  await step('Пользователь: раздел «Избранное» содержит сохранённую новость', async () => {
    await page.getByRole('link', { name: 'Избранное' }).first().click()
    await page.waitForURL(/\/bookmarks/, { timeout: 15000 })
    await page.getByRole('heading', { name: 'Избранное' }).waitFor({ state: 'visible', timeout: 15000 })
    await page.locator('article').first().waitFor({ state: 'visible', timeout: 15000 })
    const count = await page.locator('article').count()
    if (count < 1) throw new Error('В избранном нет ни одной новости')
    await page.waitForTimeout(500)
    await shot('04-bookmarks.png')
  })

  await step('Пользователь: профиль и сохранение интересов', async () => {
    await page.getByRole('button', { name: /user@pulsenews\.local/ }).first().click()
    await page.getByRole('link', { name: 'Профиль и настройки' }).first().click()
    await page.waitForURL(/\/profile/, { timeout: 15000 })
    await page.getByRole('heading', { name: 'Профиль и настройки' }).waitFor({ state: 'visible', timeout: 15000 })
    await page.getByRole('button', { name: '#ИИ', exact: true }).click()
    const responsePromise = page.waitForResponse(
      (response) => response.url().includes('/api/users/preferences') && !['GET', 'OPTIONS'].includes(response.request().method()),
      { timeout: 15000 },
    )
    await page.getByRole('button', { name: 'Сохранить настройки' }).click()
    const response = await responsePromise
    if (!response.ok()) throw new Error(`Сохранение настроек → ${response.status()}`)
    await page.getByText('Настройки интересов сохранены').waitFor({ state: 'visible', timeout: 15000 })
    await page.waitForTimeout(400)
    await shot('05-profile-saved.png', true)
  })

  await step('Аккаунт «Premium»: вход и страница премиум-подписки', async () => {
    await logout('user@pulsenews.local')
    await formLogin('premium@pulsenews.local')
    const navText = await page.getByRole('button', { name: /premium@pulsenews\.local/ }).first().innerText()
    if (!/Premium/i.test(navText)) throw new Error(`Роль Premium не отображается: ${navText}`)
    await shot('06-premium-home.png')
    await page.getByRole('link', { name: /Premium/ }).first().click()
    await page.waitForURL(/\/premium/, { timeout: 15000 })
    const premiumHeading = page.getByRole('heading', { level: 1 }).first()
    await premiumHeading.waitFor({ state: 'visible', timeout: 15000 })
    const premiumText = await premiumHeading.innerText()
    if (!/подписк|премиум|premium/i.test(premiumText)) throw new Error(`Неожиданный заголовок Premium: ${premiumText}`)
    await page.waitForTimeout(600)
    await shot('07-premium-page.png')
    accounts.push({ role: 'premium', email: 'premium@pulsenews.local', login: 'passed' })
  })

  await step('Тестовый аккаунт «Админ»: вход и панель управления', async () => {
    await logout('premium@pulsenews.local')
    await formLogin('admin@pulsenews.local')
    const navText = await page.getByRole('button', { name: /admin@pulsenews\.local/ }).first().innerText()
    if (!/Администратор/i.test(navText)) throw new Error(`Роль администратора не отображается: ${navText}`)
    await shot('08-admin-home.png')
    await page.goto(`${base}/admin`, { waitUntil: 'domcontentloaded' })
    await page.getByRole('heading', { name: 'Панель управления' }).waitFor({ state: 'visible', timeout: 15000 })
    await page.getByText('Новостей', { exact: true }).waitFor({ state: 'visible', timeout: 15000 })
    await page.locator('table').getByText('РБК').first().waitFor({ state: 'visible', timeout: 15000 })
    await page.waitForTimeout(500)
    await shot('09-admin-panel.png')
    accounts.push({ role: 'admin', email: 'admin@pulsenews.local', login: 'passed' })
    await logout('admin@pulsenews.local')
  })

  await step('Гость: редирект из «Избранного» на авторизацию', async () => {
    await page.goto(`${base}/bookmarks`, { waitUntil: 'domcontentloaded' })
    await page.waitForURL(/\/auth\?next=/, { timeout: 15000 })
    await page.getByRole('heading', { name: 'С возвращением' }).waitFor({ state: 'visible', timeout: 15000 })
    await page.waitForTimeout(400)
    await shot('10-guest-redirect.png')
  })
} catch (error) {
  failure = String(error)
  console.error('FAILED:', failure)
} finally {
  await context.close()
  let videoFile = null
  try {
    const tempVideo = await video.path()
    if (tempVideo && fs.existsSync(tempVideo)) {
      videoFile = 'defense-run.webm'
      fs.copyFileSync(tempVideo, path.join(outDir, videoFile))
    }
  } catch (error) {
    console.error('video save error:', error)
  }
  await browser.close()
  fs.rmSync(videoDir, { recursive: true, force: true })
  const result = {
    started_at_utc: startedAt.toISOString(),
    finished_at_utc: new Date().toISOString(),
    base_url: base,
    browser: `msedge (${process.env.PW_CHANNEL || 'msedge'})`,
    ok: failure === null,
    failure,
    accounts,
    steps,
    screenshots: shots,
    video: videoFile,
    responses_5xx: responses5xx,
    page_errors: pageErrors,
  }
  fs.writeFileSync(path.join(outDir, 'defense-run-result.json'), JSON.stringify(result, null, 2), 'utf8')
  console.log(JSON.stringify({ ok: result.ok, steps: steps.length, accounts: accounts.length, video: videoFile, responses_5xx: responses5xx.length, page_errors: pageErrors.length }))
  process.exit(failure === null ? 0 : 1)
}
