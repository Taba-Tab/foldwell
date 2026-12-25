/** The owner writes the guide and teaches it what customers have asked in vain. */

import { accessible, expect, role, test } from './fixtures'

test.describe('writing', () => {
  // The server refuses the first try, and the browser writes that down.
  test.use({ allowed: /422/ })

  test('an article is written, looked at, published and changed', async ({ page }) => {
    await role(page, 'owner')
    await page.goto('/office/guide')
    await expect(page.getByRole('link', { name: 'What happens when it rains?' })).toBeVisible()
    await accessible(page, 'guide')
    await page.getByRole('link', { name: 'New article' }).click()
    await page.getByLabel('Question or headline').fill('Can we rent a photo booth?')
    await page.getByLabel('Topic').fill('The party and the morning after')
    const answer = page.getByLabel('Answer')
    await answer.fill('We have no booth, but ')
    await page.getByRole('button', { name: '{items}' }).click()
    await expect(answer).toHaveValue('We have no booth, but {items}')
    await answer.pressSequentially(' other things.\n\n[Look at them](/rental)')
    await accessible(page, 'new article')

    const [preview] = await Promise.all([page.waitForEvent('popup'), page.getByRole('button', { name: 'Preview' }).click()])
    await expect(preview.getByRole('heading', { level: 1 })).toHaveText('Can we rent a photo booth?')
    await expect(preview.getByText('We have no booth, but 46 other things.')).toBeVisible()
    await expect(preview.getByText('Nobody else can see this page yet.')).toBeVisible()
    await preview.close()
    await expect(page.getByText('5 changes are not saved yet').or(page.getByText('3 changes are not saved yet'))).toBeVisible()

    // The link leads nowhere, and the page says so before a customer finds out.
    await page.getByRole('button', { name: 'Save and publish' }).click()
    await expect(page.locator('.field-problem')).toHaveText('There is no page at /rental. Please check the link.')
    await answer.fill('We have no booth, but {items} other things.\n\n[Look at them](/rentals)')
    await page.getByRole('button', { name: 'Save and publish' }).click()
    await expect(page.getByText('Saved. The website shows it now.')).toBeVisible()

    await answer.fill('We have a booth now. Call {phone}.')
    await page.getByRole('button', { name: 'Save and publish' }).click()
    await expect(page.locator('.history')).toContainText('Ingrid Solano text')
    await page.getByRole('button', { name: 'Earlier versions' }).click()
    await expect(page.getByRole('dialog').getByRole('listitem')).toHaveCount(2)
    await page.getByRole('button', { name: 'Close' }).click()
    await accessible(page, 'article')

    const [shown] = await Promise.all([page.waitForEvent('popup'), page.getByRole('link', { name: 'See the page' }).click()])
    await expect(shown).toHaveURL(/\/questions\/can-we-rent-a-photo-booth$/)
    await expect(shown.getByText('We have a booth now. Call (619) 555-0142.')).toBeVisible()
    await shown.close()

    await page.getByRole('button', { name: 'Delete this article' }).click()
    await page.getByRole('button', { name: 'Delete it' }).click()
    await expect(page.getByRole('link', { name: 'What happens when it rains?' })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Can we rent a photo booth?' })).toHaveCount(0)
  })
})

test('a question that found nothing teaches the guide', async ({ page }) => {
  await role(page, 'owner')
  await page.goto('/office/assistant')
  const list = page.locator('.question-list')
  await expect(list.getByRole('listitem')).toHaveCount(4)
  await accessible(page, 'assistant')

  await page.getByRole('button', { name: 'Teach the guide It could get really gusty' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByLabel('Words that lead to it from now on')).toHaveValue('gusty decides whether stays')
  await dialog.getByRole('button', { name: 'Teach it' }).click()
  await expect(dialog.getByText('Please choose one, or write a new article.')).toBeVisible()
  await dialog.getByLabel('Which article answers it?').selectOption('How much wind can a tent take?')
  await dialog.getByLabel('Words that lead to it from now on').fill('gusty')
  await dialog.getByRole('button', { name: 'Teach it' }).click()
  await expect(dialog.getByText('The question still finds nothing.')).toBeVisible()
  await dialog.getByLabel('Words that lead to it from now on').fill('decides whether stays')
  await dialog.getByRole('button', { name: 'Teach it' }).click()
  await expect(page.getByText('The question leads to “How much wind can a tent take?” now.')).toBeVisible()
  await expect(list.getByRole('listitem')).toHaveCount(3)

  await list.getByRole('listitem').filter({ hasText: 'portable toilets' }).getByRole('link', { name: 'Write an article' }).click()
  await expect(page.getByLabel('Question or headline')).toHaveValue('Can you bring portable toilets?')
  await page.getByLabel('Topic').fill('Planning')
  await page.getByLabel('Answer').fill('No, but we know who has them. Ask us for the address.')
  await page.getByRole('button', { name: 'Save and publish' }).click()
  await expect(page.getByText('Saved. The question finds this article now.')).toBeVisible()

  await page.goto('/office/assistant')
  await page.getByRole('button', { name: 'Put away Do you have a bouncy castle' }).click()
  await expect(list.getByRole('listitem')).toHaveCount(1)
  await page.getByRole('button', { name: 'Put away Is a photo booth possible?' }).click()
  await expect(page.getByText('None at the moment.')).toBeVisible()
  await page.goto('/questions?q=Where+do+we+get+a+portable+toilet')
  await expect(page.locator('.answer details').first()).toContainText('Can you bring portable toilets?')
})

test('the office reads the guide and cannot change it', async ({ page }) => {
  await role(page, 'office')
  await page.goto('/office/guide')
  await expect(page.getByText('Only the owner can change them.')).toBeVisible()
  await expect(page.getByRole('link', { name: 'New article' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Assistant' })).toHaveCount(0)
  const [shown] = await Promise.all([page.waitForEvent('popup'), page.getByRole('link', { name: 'How do I keep my guests warm or cool?' }).click()])
  await expect(shown).toHaveURL(/\/questions\//)
})
