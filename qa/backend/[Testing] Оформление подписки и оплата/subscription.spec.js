import { expect, test } from '../../e2e/node_modules/@playwright/test/index.mjs'

const PREMIUM = { email: 'premium@pulsenews.local', password: 'PnPremium!4Rt8wZ3n' }
const USER = { email: 'user@pulsenews.local', password: 'PnUser!7Kx9mQ2v' }

async function login(page, account) {
  await page.locator('input[type="email"]').fill(account.email)
  await page.locator('#auth-password').fill(account.password)
  await page.getByRole('button', { name: 'Войти в аккаунт', exact: true }).click()
}

test('гость → вход Premium → возврат в избранное → экспорт JSON', async ({ page }) => {
  await page.goto('/bookmarks')
  await expect(page).toHaveURL(/\/auth\?next=%2Fbookmarks/)
  await login(page, PREMIUM)
  await expect(page).toHaveURL(/\/bookmarks$/)
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Избранное')
  await expect(page.getByRole('button', { name: 'JSON', exact: true })).toBeEnabled()
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: 'JSON', exact: true }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe('bookmarks.json')
  const stream = await download.createReadStream()
  const chunks = []
  for await (const chunk of stream) chunks.push(chunk)
  const data = JSON.parse(Buffer.concat(chunks).toString('utf8'))
  expect(data.length).toBeGreaterThan(0)
  expect(data[0]).toHaveProperty('title')
})

test('обычный пользователь видит предложение Premium без кнопок экспорта', async ({ page }) => {
  await page.goto('/auth?next=%2Fbookmarks')
  await login(page, USER)
  await expect(page).toHaveURL(/\/bookmarks$/)
  await expect(page.getByRole('link', { name: 'Экспорт на Premium' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'JSON', exact: true })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'CSV', exact: true })).toHaveCount(0)
  const storage = await page.evaluate(() => Object.fromEntries(Object.entries(localStorage)))
  expect(Object.keys(storage).some((key) => /token|access|refresh/i.test(key))).toBe(false)

  const loginResponse = await page.request.post('/api/auth/login', { data: USER })
  expect(loginResponse.ok()).toBeTruthy()
  const token = (await loginResponse.json()).access_token
  const response = await page.request.get('/api/bookmarks/export', { headers: { Authorization: `Bearer ${token}` } })
  expect(response.status()).toBe(403)
})
