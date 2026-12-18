import { defineConfig } from '../../e2e/node_modules/@playwright/test/index.mjs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../../../', import.meta.url))
const database = join(tmpdir(), `premium-qa-${Date.now()}.db`).replaceAll('\\', '/')
export default defineConfig({
  testDir: '.', testMatch: 'subscription.spec.js', workers: 1, timeout: 60000,
  expect: { timeout: 10000 }, reporter: 'list',
  use: { baseURL: 'http://127.0.0.1:5173', browserName: 'chromium', headless: true },
  webServer: [
    { command: 'python scripts/seed_dev.py && python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000', cwd: root,
      url: 'http://127.0.0.1:8000/api/tags', timeout: 120000,
      env: { DATABASE_URL: `sqlite:///${database}`, SEED_ON_START: 'true', ENABLE_SCHEDULER: 'false', ENV: 'development', SECRET_KEY: 'premium-e2e-tests-at-least-32-characters' } },
    { command: 'npm run dev -- --host 127.0.0.1', cwd: join(root, 'frontend'), url: 'http://127.0.0.1:5173', timeout: 120000 },
  ],
})
