import { expect, test } from './support.ts'

test('the public homepage separates permanent accounts from demos', async ({ page }) => {
  await page.goto('/')

  await expect(page.getByRole('heading', { name: 'Make it yours' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Just exploring? Try a demo' })).toBeVisible()
  await expect(page.getByText(/Demo accounts are temporary and start fresh/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Continue as Aarav Sharma' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Continue as Priya Jain' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Continue as Rahul Verma' })).toBeVisible()

  await page.getByRole('link', { name: 'Create Account' }).click()
  await expect(page).toHaveURL(/\/register$/)
})

test('a demo profile creates an isolated session and shows the demo indicator', async ({ page }) => {
  await page.goto('/login')

  await expect(page.getByRole('heading', { name: 'Try a Demo Account' })).toBeVisible()
  await page.getByRole('button', { name: 'Continue as Aarav Sharma' }).click()

  await expect(page).toHaveURL(/\/$/)
  await expect(page.getByText('Demo account', { exact: true })).toBeVisible()
})
