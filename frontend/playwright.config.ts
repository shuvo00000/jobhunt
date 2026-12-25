import { defineConfig } from '@playwright/test'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

// Each run gets its own empty database, so your real one is never touched.
process.env.JOBHUNT_E2E_FOLDER ??= mkdtempSync(join(tmpdir(), 'jobhunt-e2e-'))
const python = process.platform === 'win32' ? '.venv\\Scripts\\python' : '.venv/bin/python'

export default defineConfig({
  testDir: 'e2e',
  projects: [{ name: 'app', testMatch: 'app.spec.ts' }, { name: 'accessibility', testMatch: 'accessibility.spec.ts', dependencies: ['app'] }],
  workers: 1,
  use: {
    baseURL: 'http://127.0.0.1:8123',
    screenshot: 'only-on-failure',
    // Windows already has Edge, so no browser download is needed there.
    channel: process.platform === 'win32' ? 'msedge' : undefined,
  },
  webServer: {
    command: `${python} -m backend --port 8123`,
    cwd: '..',
    url: 'http://127.0.0.1:8123/api/health',
    env: { JOBHUNT_DB: join(process.env.JOBHUNT_E2E_FOLDER, 'jobs.db'), AI_PROVIDER: 'off' },
  },
})
