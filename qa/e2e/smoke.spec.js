import { expect, test } from '@playwright/test'

async function demoLogin(page, label) {
  await page.goto('/auth')
  await page.getByRole('button', { name: label, exact: true }).click()
  await page.waitForURL('**/')
  await expect(page.getByRole('button', { name: /pulsenews\.local/i }).first()).toBeVisible()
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
  await expect(page.getByRole('link', { name: 'Первоисточник' }).first()).toBeVisible()
})

test('вход демо-пользователя и закладка', async ({ page }) => {
  await demoLogin(page, 'Пользователь')
  const bookmarkButton = page.getByRole('button', { name: 'Добавить в закладки' }).first()
  await bookmarkButton.click()
  await page.getByRole('link', { name: 'Избранное' }).first().click()
  await expect(page).toHaveURL(/\/bookmarks/)
  await expect(page.getByRole('heading', { name: 'Избранное' })).toBeVisible()
  await expect(page.locator('article').first()).toBeVisible()
  expect(await page.locator('article').count()).toBeGreaterThan(0)
})

test('профиль: сохранение интересов', async ({ page }) => {
  await demoLogin(page, 'Пользователь')
  await page.goto('/profile')
  await expect(page.getByRole('heading', { name: 'Профиль и настройки' })).toBeVisible()
  await page.getByRole('button', { name: '#ИИ', exact: true }).click()
  await page.getByRole('button', { name: 'Сохранить настройки' }).click()
  await expect(page.getByText('Настройки интересов сохранены')).toBeVisible()
})

test('админ-панель: статистика, источники и вкладка тегов (Page 8)', async ({ page }) => {
  await demoLogin(page, 'Админ')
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
  await expect(page.getByText(/Демо-режим: токен сброса/i)).toBeVisible()
  await page.locator('input[type="password"]').fill('DemoNewPass123!')
  await page.getByRole('button', { name: 'Установить новый пароль' }).click()
  await expect(page.getByText(/Пароль (успешно изменён|сброшен)/i)).toBeVisible()
})

test('гость получает редирект на авторизацию из закладок', async ({ page }) => {
  await page.goto('/bookmarks')
  await expect(page).toHaveURL(/\/auth\?next=/)
  await expect(page.getByRole('heading', { name: 'С возвращением' })).toBeVisible()
})
