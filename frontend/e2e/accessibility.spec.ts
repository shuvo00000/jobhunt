import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

// Runs after app.spec.ts, which leaves a profile, an application and documents to look at.
const PAGES = ['/', '/jobs', '/recommended', '/saved', '/applications', '/assistant', '/assistant/1', '/profile', '/documents', '/documents/2', '/skills', '/interviews', '/interviews/1', '/analytics', '/automation', '/settings']

for (const theme of ['dark', 'light']) {
  test(`no accessibility problems in the ${theme} theme`, async ({ page }) => {
    test.setTimeout(90_000)
    await page.addInitScript((value) => localStorage.setItem('theme', value), theme)
    const jobs = await (await page.request.get('/api/applications')).json()
    const found: string[] = []
    for (const path of [...PAGES, `/jobs/${jobs[0].uid}`, `/applications/${jobs[0].uid}`]) {
      await page.goto(path)
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      await page.waitForLoadState('networkidle')
      const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
      found.push(...result.violations.map((item) => `${path} ${item.id}: ${item.nodes.length}x ${item.nodes[0].html.slice(0, 140)} ${item.nodes[0].any[0]?.message ?? ''}`))
    }
    expect(found).toEqual([])
  })
}
