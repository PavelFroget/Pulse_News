import { defineConfig } from '@playwright/test'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../../../', import.meta.url))
const database = join(tmpdir(), `pulsenews-admin-${process.pid}-${Date.now()}.db`).replaceAll('\\', '/')

export default defineConfig({
  testDir: '.',
  testMatch: 'admin.spec.js',
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: 'list',
  use: { baseURL: 'http://127.0.0.1:5173', browserName: 'chromium', headless: true, trace: 'retain-on-failure' },
  webServer: [
    {
      command: 'python scripts/seed_dev.py && python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000',
      cwd: root,
      url: 'http://127.0.0.1:8000/api/tags',
      timeout: 120_000,
      env: {
        DATABASE_URL: `sqlite:///${database}`,
        SEED_ON_START: 'true',
        ENABLE_SCHEDULER: 'false',
        ENV: 'development',
        SECRET_KEY: 'qa-admin-ci-secret-key-at-least-32-characters',
      },
    },
    { command: 'npm run dev -- --host 127.0.0.1', cwd: resolve(root, 'frontend'), url: 'http://127.0.0.1:5173', timeout: 120_000 },
  ],
})
