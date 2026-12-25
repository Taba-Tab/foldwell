import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'

import { Guard } from './Guard'

const Broken = (): never => { throw new Error('a mistake in the code') }

test('a page that breaks says so and offers a way out', () => {
  const quiet = vi.spyOn(console, 'error').mockImplementation(() => undefined)
  render(<Guard><Broken /></Guard>)
  expect(screen.getByRole('alert').textContent).toContain('Everything that was saved is safe')
  expect(screen.getByRole('button', { name: 'Load the page again' })).toBeDefined()
  quiet.mockRestore()
})

test('a page that works is shown as it is', () => {
  render(<Guard><p>Fine</p></Guard>)
  expect(screen.getByText('Fine')).toBeDefined()
})
