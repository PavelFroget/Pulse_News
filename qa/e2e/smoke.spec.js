import { expect, test } from '@playwright/test'

const ACCOUNTS = {
  user: { email: 'user@pulsenews.local', password: 'PnUser!7Kx9mQ2v' },
  admin: { email: 'admin@pulsenews.local', password: 'PnAdmin!6Hs2yL9c' },
}

async function loginAs(page, account) {
  await page.goto('/auth')
  await page.locator('input[type="email"]').fill(account.email)
  await page.locator('#auth-password').fill(account.password)
  await page.getByRole('button', { name: 'Войти в аккаунт', exact: true }).click()
  await page.waitForURL('**/')
  await expect(page.getByRole('button', { name: new RegExp(account.email.replace('.', '\\.'), 'i') }).first()).toBeVisible()
}

test('главная страница: hero, вкладки и лента', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Новости без шума')
  await expect(page.getByRole('button', { name: /Все новости/ })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Рекомендации' })).toBeVisible()
  const cards = page.locator('article')
  await expect(cards.first()).toBeVisible()
  expect(await cards.count()).toBeGreaterThan(3)
  await expect(page.getByText('Фильтры ленты')).toBeVisible()
})

test('главная страница: интерактивная 3D планета', async ({ page }) => {
  await page.goto('/')
  const canvas = page.locator('canvas')
  await expect(canvas.first()).toBeVisible()
})

test('страница новости для гостя', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: 'Читать материал' }).first().click()
  await expect(page).toHaveURL(/\/news\/\d+/)
  await expect(page.getByRole('heading', { level: 1 })).not.toBeEmpty()
  await expect(page.getByRole('link', { name: 'Первоисточник' })).toBeVisible()
})

test('вход пользователя и закладка', async ({ page }) => {
  await loginAs(page, ACCOUNTS.user)
  const bookmarkButton = page.getByRole('button', { name: 'Добавить в закладки' }).first()
  await bookmarkButton.click()
  await page.getByRole('link', { name: 'Избранное' }).first().click()
  await expect(page).toHaveURL(/\/bookmarks/)
  await expect(page.getByRole('heading', { name: 'Избранное' })).toBeVisible()
  await expect(page.locator('article').first()).toBeVisible()
  expect(await page.locator('article').count()).toBeGreaterThan(0)
})

test('профиль: сохранение интересов', async ({ page }) => {
  await loginAs(page, ACCOUNTS.user)
  await page.goto('/profile')
  await expect(page.getByRole('heading', { name: 'Профиль и настройки' })).toBeVisible()
  await page.getByRole('button', { name: '#ИИ', exact: true }).click()
  await page.getByRole('button', { name: 'Сохранить настройки' }).click()
  await expect(page.getByText('Настройки интересов сохранены')).toBeVisible()
})

test('сессия: reload восстанавливает вход, выход завершает сессию, токенов нет в localStorage', async ({ page }) => {
  await loginAs(page, ACCOUNTS.user)
  const storage = await page.evaluate(() => Object.fromEntries(Object.entries(localStorage)))
  expect(Object.keys(storage).some((key) => /token|access|refresh/i.test(key))).toBe(false)
  expect(JSON.stringify(storage)).not.toContain('access_token')
  expect(JSON.stringify(storage)).not.toContain('refresh_token')

  await page.reload()
  await expect(page.getByRole('button', { name: /user@pulsenews\.local/i }).first()).toBeVisible()

  await page.getByRole('button', { name: /user@pulsenews\.local/i }).first().click()
  await page.getByRole('button', { name: /Выйти/i }).click()
  await expect(page.getByRole('link', { name: /Войти/i }).first()).toBeVisible()
  await page.reload()
  await expect(page.getByRole('link', { name: /Войти/i }).first()).toBeVisible()
})

test('админ-панель: статистика, источники и вкладка тегов (Page 8)', async ({ page }) => {
  await loginAs(page, ACCOUNTS.admin)
  await page.goto('/admin')
  await expect(page.getByRole('heading', { name: 'Панель управления' })).toBeVisible()
  await expect(page.getByText('Новостей', { exact: true })).toBeVisible()
  await expect(page.locator('table').getByText('РБК').first()).toBeVisible()

  // Check Users tab
  await page.getByRole('button', { name: /Пользователи/i }).click()
  await expect(page.locator('table').getByText('admin@pulsenews.local')).toBeVisible()

  // Check Tags tab
  await page.getByRole('button', { name: /Теги/i }).click()
  await expect(page.getByText(/taxonomy:\/\/tags/i)).toBeVisible()
})

test('восстановление доступа (сценарий Забыли пароль)', async ({ page }) => {
  await page.goto('/auth')
  await page.getByRole('button', { name: 'Забыли пароль?' }).click()
  await expect(page.getByRole('heading', { name: 'Восстановление доступа' })).toBeVisible()
  await page.locator('input[type="email"]').fill('user@pulsenews.local')
  await page.getByRole('button', { name: 'Запросить токен сброса' }).click()
  await expect(page.getByText(/Если аккаунт существует/i)).toBeVisible()
  await expect(page.getByText('Токен сброса')).toBeVisible()
  await expect(page.getByText('Новый пароль', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Установить новый пароль' })).toBeVisible()
})

test('гость получает редирект на авторизацию из закладок', async ({ page }) => {
  await page.goto('/bookmarks')
  await expect(page).toHaveURL(/\/auth\?next=/)
  await expect(page.getByRole('heading', { name: 'С возвращением' })).toBeVisible()
})
