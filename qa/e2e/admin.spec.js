import { expect, test } from '@playwright/test'

const USER = { email: 'user@pulsenews.local', password: 'PnUser!7Kx9mQ2v' }
const ADMIN = { email: 'admin@pulsenews.local', password: 'PnAdmin!6Hs2yL9c' }

async function login(page, account) {
  await page.goto('/auth')
  await page.locator('input[type="email"]').fill(account.email)
  await page.locator('#auth-password').fill(account.password)
  await page.getByRole('button', { name: 'Войти в аккаунт', exact: true }).click()
  await page.waitForURL('**/')
}

test('гость перенаправляется на вход', async ({ page }) => {
  await page.goto('/admin')
  await expect(page).toHaveURL(/\/auth\?next=%2Fadmin/)
})

test('пользователь не имеет доступа к панели', async ({ page }) => {
  await login(page, USER)
  await page.goto('/admin')
  await expect(page).toHaveURL(/\/403$/)
  await expect(page.getByRole('heading', { name: 'Панель управления' })).toHaveCount(0)
})

test('администратор: вкладки, создание и удаление тега, изменение статуса источника', async ({ page }) => {
  await login(page, ADMIN)
  const unique = `qa-${Date.now()}`
  const created = []
  // Cleanup only records created by this test, including on assertion failure.
  page.on('response', async response => {
    if (response.request().method() === 'POST' && response.status() === 201 && /\/api\/(tags|sources)$/.test(response.url())) {
      const data = await response.json()
      created.push({ path: new URL(response.url()).pathname, id: data.id })
    }
  })
  try {
    await page.goto('/admin')
    await expect(page.getByRole('heading', { name: 'Панель управления' })).toBeVisible()
    await expect(page.locator('table tbody tr').first()).toBeVisible()
    await page.getByRole('button', { name: 'ПОЛЬЗОВАТЕЛИ', exact: true }).click()
    await expect(page.locator('table').getByText('admin@pulsenews.local', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'СОСТОЯНИЕ СИСТЕМЫ', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Парсеры', exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'ТЕГИ', exact: true }).click()
    await page.getByLabel('Название тега').fill(unique)
    await page.getByLabel('Slug', { exact: true }).fill(unique)
    await page.getByRole('button', { name: 'Создать тег', exact: true }).click()
    const tag = page.locator('span').filter({ has: page.locator('button[title="Удалить тег"]') }).filter({ hasText: `#${unique}` })
    await expect(tag).toBeVisible()
    await page.reload()
    await page.getByRole('button', { name: 'ТЕГИ', exact: true }).click()
    await expect(tag).toBeVisible()
    page.once('dialog', dialog => dialog.accept())
    await tag.locator('button[title="Удалить тег"]').click()
    await expect(tag).toHaveCount(0)

    await page.getByRole('button', { name: 'ИСТОЧНИКИ', exact: true }).click()
    await page.getByLabel('Название', { exact: true }).fill(unique)
    await page.getByLabel('URL', { exact: true }).fill(`https://example.invalid/${unique}`)
    await page.getByRole('button', { name: 'Добавить источник', exact: true }).click()
    const row = page.getByRole('row').filter({ hasText: unique })
    await expect(row).toBeVisible()
    await row.getByRole('button', { name: 'Пауза', exact: true }).click()
    await expect(row.getByText('paused', { exact: true })).toBeVisible()
    await page.reload()
    await expect(row.getByText('paused', { exact: true })).toBeVisible()
    await row.getByRole('button', { name: 'Активировать', exact: true }).click()
    await expect(row.getByText('active', { exact: true })).toBeVisible()
    page.once('dialog', dialog => dialog.accept())
    await row.getByRole('button', { name: 'Удалить', exact: true }).click()
    await expect(row).toHaveCount(0)
    await page.reload()
    await expect(row).toHaveCount(0)
    await page.getByRole('button', { name: 'ТЕГИ', exact: true }).click()
    await expect(tag).toHaveCount(0)
  } finally {
    // Auth tokens live in memory, so obtain a fresh admin access token via the API.
    const loginResponse = await page.request.post('/api/auth/login', { data: ADMIN })
    if (loginResponse.ok()) {
      const token = (await loginResponse.json()).access_token
      for (const item of created.reverse()) {
        const response = await page.request.delete(`${item.path}/${item.id}`, { headers: { Authorization: `Bearer ${token}` } })
        expect([204, 404]).toContain(response.status())
      }
    }
  }
})
