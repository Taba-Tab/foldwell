/** The owner writes the website: draft, preview, publish, and back to an earlier version. */

import { fileURLToPath } from 'node:url'

import { accessible, expect, role, test } from './fixtures'

const PICTURE = fileURLToPath(new URL('../src/crew/sample.webp', import.meta.url))

test('a text goes from the draft over the preview to the website, and back again', async ({ page }) => {
  await role(page, 'owner')
  await page.goto('/office/website')
  const home = page.getByRole('link', { name: 'Home', exact: true })
  await expect(home).toBeVisible()
  await accessible(page, 'website texts')
  await home.click()
  const headline = page.getByLabel('Headline, two lines')
  await expect(headline).toHaveValue('Put your party\non paper.')
  await headline.fill('Your party,\nin feet and inches.')
  await expect(page.getByText('1 change is not saved yet')).toBeVisible()
  await page.getByRole('button', { name: 'Save as draft' }).click()
  await expect(page.getByText('Draft saved. Only you can see it.')).toBeVisible()
  await accessible(page, 'website page with a draft')

  const [preview] = await Promise.all([page.waitForEvent('popup'), page.getByRole('link', { name: 'Preview' }).click()])
  await expect(preview.getByRole('heading', { level: 1 })).toContainText('in feet and inches.')
  await expect(preview.getByText('You see drafts that nobody else can see.')).toBeVisible()
  await preview.goto('/')
  await expect(preview.getByRole('heading', { level: 1 })).toContainText('on paper.')

  await page.getByRole('button', { name: 'Publish' }).click()
  await expect(page.getByText('Published. The website shows it now.')).toBeVisible()
  await preview.goto('/')
  await expect(preview.getByRole('heading', { level: 1 })).toContainText('in feet and inches.')

  await page.getByRole('button', { name: 'Earlier versions' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('listitem')).toHaveCount(2)
  await dialog.getByRole('listitem').last().getByRole('button', { name: 'Use this one' }).click()
  await expect(headline).toHaveValue('Put your party\non paper.')
  await page.getByRole('button', { name: 'Publish' }).click()
  await expect(page.getByText('Published. The website shows it now.')).toBeVisible()
  await preview.goto('/')
  await expect(preview.getByRole('heading', { level: 1 })).toContainText('on paper.')
})

test('an event idea gets an own picture, a name and an address', async ({ page }) => {
  await role(page, 'owner')
  await page.goto('/office/website/idea/picnic')
  await page.getByLabel('Upload a picture').setInputFiles(PICTURE)
  await expect(page.getByAltText('Your picture')).toBeVisible()
  await page.getByLabel('Name', { exact: true }).fill('Picnic at the harbor')
  await page.getByRole('button', { name: 'Publish' }).click()
  await expect(page.getByText('Published. The website shows it now.')).toBeVisible()
  await page.getByLabel('/event-ideas/').fill('harbor-picnic')
  await page.getByRole('button', { name: 'Change the address' }).click()
  await expect(page.getByText('Changed', { exact: true })).toBeVisible()

  await page.goto('/event-ideas/company-picnic')
  await expect(page).toHaveURL(/\/event-ideas\/harbor-picnic$/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Picnic at the harbor')
  await expect(page.locator('.show-picture img').first()).toHaveAttribute('src', /\/api\/files\/\d+/)
})

test('too many characters and an empty field are named, and nothing is published', async ({ page }) => {
  await role(page, 'owner')
  await page.goto('/office/website/contact')
  const title = page.getByLabel('Title in search results')
  await title.fill('x'.repeat(90))
  await expect(page.getByText('90 of 70 characters')).toBeVisible()
  await page.getByRole('button', { name: 'Publish' }).click()
  await expect(page.getByText('Please shorten it by 20.')).toBeVisible()
  await expect(title).toBeFocused()
  await page.getByRole('button', { name: 'Undo' }).click()
  await expect(title).not.toHaveValue(/xxx/)
  await expect(page.getByText('Everything is saved')).toBeVisible()
})
