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

async function checkout(page, plan = 'monthly') {
  const created = await page.request.post('/api/auth/register', { data: {
    email: `qa26-${crypto.randomUUID()}@example.test`, password: 'TestPremium26!',
  } })
  expect(created.status()).toBe(201)
  const session = await created.json()
  await page.goto('/')
  await page.evaluate(({ access_token, refresh_token, user }) => {
    localStorage.setItem('pn_access', access_token)
    localStorage.setItem('pn_refresh', refresh_token)
    localStorage.setItem('pn_user', JSON.stringify(user))
  }, session)
  await page.goto(`/premium?plan=${plan}&checkout=1`)
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('checkbox').check()
  return { dialog, submit: dialog.getByRole('button', { name: /Проверить оплату/ }),
    headers: { Authorization: `Bearer ${session.access_token}` } }
}

test('годовой тариф: загрузка, двойной клик и статус без ошибок консоли', async ({ page }) => {
  const errors = []
  page.on('pageerror', err => errors.push(err.message))
  page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()) })
  const { dialog, submit, headers } = await checkout(page, 'annual')
  await expect(dialog).toContainText('оплата за год')
  const requests = []
  let release
  const gate = new Promise(resolve => { release = resolve })
  await page.route('**/api/subscriptions', async route => {
    requests.push(route.request())
    await gate
    await route.continue()
  })
  try {
    await submit.dblclick()
    await expect(dialog.getByRole('button', { name: /Проводим платёж/ })).toBeDisabled()
    expect(requests).toHaveLength(1)
    expect(requests[0].postDataJSON()).toEqual({ plan_id: 'annual', payment_method_token: 'pm_demo' })
    expect(requests[0].headers()['idempotency-key']).toBeTruthy()
  } finally { release() }
  await expect(page.getByRole('heading', { name: 'Оплата прошла успешно' })).toBeVisible()
  const sub = await (await page.request.get('/api/subscriptions/me', { headers })).json()
  expect(sub).toMatchObject({ status: 'active', plan: { id: 'annual', currency: 'RUB', price: 240000 } })
  expect((await page.request.get('/api/bookmarks/export', { headers })).status()).toBe(200)
  expect(errors).toEqual([])
})

test('отмена до оплаты и отказ имитатора оставляют бесплатный доступ, повтор успешен', async ({ page }) => {
  const { dialog, submit, headers } = await checkout(page)
  let attempts = 0
  page.on('request', req => { if (req.method() === 'POST' && req.url().endsWith('/api/subscriptions')) attempts++ })
  await dialog.getByRole('button', { name: 'Отмена', exact: true }).click()
  await expect(dialog).toHaveCount(0)
  expect(attempts).toBe(0)
  await page.goto('/premium?plan=monthly&checkout=1')
  await dialog.getByRole('checkbox').check()
  await dialog.getByRole('combobox').selectOption('timeout')
  const timeoutResponse = page.waitForResponse(res => res.url().endsWith('/api/subscriptions') && res.status() === 504)
  await submit.click()
  await timeoutResponse
  await expect(dialog.getByRole('alert')).toContainText('не ответил вовремя')
  expect((await page.request.get('/api/bookmarks/export', { headers })).status()).toBe(403)
  await dialog.getByRole('combobox').selectOption('declined')
  await submit.click()
  await expect(dialog.getByRole('alert')).toContainText('отклонил')
  expect((await page.request.get('/api/bookmarks/export', { headers })).status()).toBe(403)
  await dialog.getByRole('combobox').selectOption('')
  await submit.click()
  await expect(page.getByRole('heading', { name: 'Оплата прошла успешно' })).toBeVisible()
  expect(attempts).toBe(3)
})

test('сервер принял платёж, ответ потерян: повтор сохраняет ключ и результат', async ({ page }) => {
  const { dialog, submit } = await checkout(page)
  const receipts = []
  const keys = []
  await page.route('**/api/subscriptions', async route => {
    keys.push(route.request().headers()['idempotency-key'])
    const result = await route.fetch()
    receipts.push(await result.json())
    if (keys.length === 1) await route.abort('timedout')
    else await route.fulfill({ response: result })
  })
  await submit.click()
  await expect(dialog.getByRole('alert')).toContainText('не ответил вовремя')
  await submit.click()
  await expect(page.getByRole('heading', { name: 'Оплата прошла успешно' })).toBeVisible()
  expect(keys).toHaveLength(2)
  expect(keys[1]).toBe(keys[0])
  expect(receipts[1]).toEqual(receipts[0])
})

test('отложенная оплата показывает ожидание подтверждения и сохраняет закрытый доступ', async ({ page }) => {
  const { dialog, submit, headers } = await checkout(page)
  await page.route('**/api/subscriptions', route => route.continue({ postData: JSON.stringify({
    plan_id: 'monthly', payment_method_token: 'pm_pending',
  }) }))
  await submit.click()
  await expect(dialog.getByRole('alert')).toContainText('ожидает подтверждения')
  expect((await page.request.get('/api/bookmarks/export', { headers })).status()).toBe(403)
})
