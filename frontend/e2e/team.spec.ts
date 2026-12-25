import { accessible, expect, role, test } from './fixtures'

// The frames of the letters run no scripts, and Chrome reports that when the accessibility check tries.
test.use({ allowed: /Blocked script execution/ })

test('the owner invites somebody, and the new person starts with a password of their own', async ({ page, browser, baseURL }) => {
  await role(page, 'owner')
  await page.goto('/office/team')
  await expect(page.getByRole('row', { name: /Dele Okoro/ })).toContainText('In the team')
  await accessible(page, 'team')

  await page.getByRole('button', { name: 'Invite somebody' }).click()
  await accessible(page, 'invitation dialog')
  await page.getByLabel('Name').fill('Nia Castellanos')
  await page.getByLabel('Email').fill('nia@example.com')
  await page.getByRole('button', { name: 'Send the invitation' }).click()
  await expect(page.getByRole('row', { name: /Nia Castellanos/ })).toContainText('Invited, not signed in yet')

  // The demo keeps all letters. The link in it really works, also in a browser that knows nothing of this company.
  await page.getByRole('link', { name: 'Open the demo mailbox' }).click()
  await page.getByText('Your access to the office').first().click()
  const link = await page.frameLocator('iframe').first().getByRole('link', { name: 'Choose a password' }).getAttribute('href')
  const other = await browser.newContext({ baseURL: baseURL! })
  const phone = await other.newPage()
  await phone.goto(new URL(link!).pathname + new URL(link!).hash)
  await accessible(phone, 'choosing a password')
  await phone.getByLabel('Your new password').fill('three yellow folding chairs')
  await phone.getByRole('button', { name: 'Save and start' }).click()
  await expect(phone).toHaveURL(/\/crew/)
  await expect(phone.getByText('Nia', { exact: false }).first()).toBeVisible()

  await page.goto('/office/team')
  await page.getByRole('button', { name: 'Change Nia Castellanos' }).click()
  await page.getByRole('button', { name: 'Take out of the team' }).click()
  await expect(page.getByText('Nia Castellanos is signed out everywhere.')).toBeVisible()
  await phone.goto('/office')
  await expect(phone.getByRole('heading', { name: 'The office' })).toBeVisible()
  await other.close()
})
