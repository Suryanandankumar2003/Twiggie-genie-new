import { createHash, randomBytes } from 'node:crypto'
import { createServer } from 'node:http'
import { once } from 'node:events'

import { API, PASSWORD, expect, registerUser, test } from './support.ts'

// This test handles real, short-lived credentials. Keep them out of artifacts.
test.use({ trace: 'off', screenshot: 'off' })

for (const allow of [true, false]) {
  test(
    allow
      ? 'approve OAuth, exchange the code and revoke from Connected applications'
      : 'denying OAuth returns state without issuing a code or grant',
    async ({ page }) => {
      const user = await registerUser(page.request)
      const verifier = randomBytes(48).toString('base64url')
      const state = randomBytes(16).toString('hex')
      const listener = createServer((_request, response) => {
        response.writeHead(200, { 'Content-Type': 'text/plain', 'Cache-Control': 'no-store' })
        response.end('Local OAuth callback')
      })
      listener.listen(0, '127.0.0.1')
      await once(listener, 'listening')
      try {
        const address = listener.address()
        if (!address || typeof address === 'string') throw new Error('Missing callback port')
        const callback = `http://127.0.0.1:${address.port}/return`
        const registration = await page.request.post(API + '/register', {
          data: {
            client_name: 'Twiggy browser test',
            redirect_uris: [callback],
            token_endpoint_auth_method: 'none',
          },
        })
        expect(registration.status()).toBe(201)
        const { client_id } = await registration.json()
        const query = new URLSearchParams({
          response_type: 'code',
          client_id,
          redirect_uri: callback,
          scope: 'commerce:read',
          resource: API + '/mcp',
          state,
          code_challenge_method: 'S256',
          code_challenge: createHash('sha256').update(verifier).digest('base64url'),
        })
        await page.goto(API + '/authorize?' + query)
        await page.locator('input[name=email]').fill(user.email)
        await page.locator('input[name=password]').fill(PASSWORD)
        await page.getByRole('button', { name: 'Log in', exact: true }).click()
        await expect(page.getByRole('heading', { name: 'Authorize AI assistant' })).toBeVisible()
        await expect(page.getByText('Twiggy browser test')).toBeVisible()
        await expect(page.getByText(user.email, { exact: true }).first()).toBeVisible()
        await expect(page.getByText(new URL(callback).origin, { exact: true })).toBeVisible()
        await expect(page.getByText('commerce:read')).toBeVisible()
        await expect(page.getByText('commerce:write')).toHaveCount(0)
        await page.getByRole('button', { name: allow ? 'Allow access' : 'Deny' }).click()
        await page.waitForURL((url) => url.origin + url.pathname === callback)
        const params = new URL(page.url()).searchParams
        expect(params.get('state')).toBe(state)
        expect(params.get('iss')).toBe(API)
        const section = page.locator('section').filter({ hasText: 'Connected applications' })
        await page.goto('/integrations')
        if (!allow) {
          expect(params.has('code')).toBe(false)
          expect(params.get('error')).toBe('access_denied')
          await expect(section.getByText('No OAuth applications are connected.')).toBeVisible()
          return
        }
        await expect(section.getByText('pending', { exact: true })).toBeVisible()
        const exchange = await page.request.post(API + '/token', {
          form: {
            grant_type: 'authorization_code',
            client_id,
            code: params.get('code') ?? '',
            code_verifier: verifier,
            redirect_uri: callback,
            resource: API + '/mcp',
          },
        })
        expect(exchange.status()).toBe(200)
        const credentials = await exchange.json()
        await page.reload()
        await expect(section.getByText('active', { exact: true })).toBeVisible()
        await expect(section.getByText('Twiggy browser test')).toBeVisible()
        await section.getByRole('button', { name: 'Revoke' }).click()
        await expect(section.getByText('revoked', { exact: true })).toBeVisible()
        await expect(section.getByRole('button', { name: 'Revoke' })).toHaveCount(0)
        const denied = await page.request.post(API + '/mcp', {
          headers: {
            Authorization: `Bearer ${credentials.access_token}`,
            Accept: 'application/json, text/event-stream',
          },
          data: { jsonrpc: '2.0', id: 1, method: 'tools/list' },
        })
        expect(denied.status()).toBe(401)
        const refresh = await page.request.post(API + '/token', {
          form: {
            client_id,
            grant_type: 'refresh_token',
            refresh_token: credentials.refresh_token,
          },
        })
        expect(refresh.status()).toBe(400)
      } finally {
        listener.close()
        listener.closeAllConnections()
      }
    },
  )
}
