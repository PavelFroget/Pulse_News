import { expect, test } from '../../e2e/node_modules/@playwright/test/index.mjs'

test('гость → вход Premium → возврат в избранное → экспорт JSON', async ({ page }) => {
  await page.goto('/bookmarks')
  await expect(page).toHaveURL(/\/auth\?next=%2Fbookmarks/)
  await page.getByRole('button', { name: 'Premium', exact: true }).click()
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
  await page.getByRole('button', { name: 'Пользователь', exact: true }).click()
  await expect(page).toHaveURL(/\/bookmarks$/)
  await expect(page.getByRole('link', { name: 'Экспорт на Premium' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'JSON', exact: true })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'CSV', exact: true })).toHaveCount(0)
  const token = await page.evaluate(() => localStorage.getItem('pn_access'))
  const response = await page.request.get('/api/bookmarks/export', { headers: { Authorization: `Bearer ${token}` } })
  expect(response.status()).toBe(403)
})

test('тестовая оплата без карты, отмена и доступ до конца периода', async ({ page }) => {
  await page.goto('/auth?next=%2Fpremium%3Fcheckout%3D1%26plan%3Dmonthly')
  await page.getByRole('button', { name: 'Пользователь', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  await expect(dialog.locator('input:not([type="checkbox"])')).toHaveCount(0)
  await dialog.getByRole('checkbox').check()
  await dialog.getByRole('button', { name: /Проверить оплату/ }).click()
  await expect(page.getByRole('heading', { name: 'Оплата прошла успешно' })).toBeVisible()
  await page.goto('/premium')
  await page.getByRole('button', { name: 'Отключить автопродление' }).click()
  await expect(page.getByText('Выключено', { exact: true })).toBeVisible()
  await page.goto('/bookmarks')
  await expect(page.getByRole('button', { name: 'JSON', exact: true })).toBeVisible()
})
