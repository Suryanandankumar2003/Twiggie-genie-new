import { expect, logInNewUser, test } from './support.ts'

test('an authenticated user can generate, copy and revoke an MCP token', async ({ page }) => {
  await logInNewUser(page)
  await page.goto('/integrations')

  await expect(page.getByRole('heading', { name: 'AI Integrations' })).toBeVisible()
  await expect(page.getByText(/^Streamable HTTP with OAuth 2\.1 Authorization Code/)).toBeVisible()
  await expect(page.getByText('http://localhost:8020/mcp', { exact: true })).toBeVisible()

  await page.getByRole('button', { name: 'Generate access token' }).click()
  await expect(page.getByText('Copy this token now')).toBeVisible()
  await expect(page.getByText(/^tg_mcp_[A-Za-z0-9_-]{20,}$/)).toBeVisible()
  await page.getByRole('button', { name: 'Copy' }).click()
  await expect(page.getByRole('button', { name: 'Copied' })).toBeVisible()

  await page.getByRole('button', { name: 'Revoke' }).click()
  await expect(page.getByText('revoked', { exact: true })).toBeVisible()
  await expect(page.getByText('Copy this token now')).toHaveCount(0)
})
