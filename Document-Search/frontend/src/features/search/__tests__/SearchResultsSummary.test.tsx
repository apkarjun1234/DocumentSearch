// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { SearchResultsSummary } from '../SearchResultsSummary'

afterEach(cleanup)

it('labels candidate totals and warns when the limit is reached', () => {
  render(<SearchResultsSummary total={3} shown={2} tookMs={42} candidateLimitReached />)
  expect(screen.getByText(/3 ranked documents in the current candidate set/)).toBeTruthy()
  expect(screen.getByText(/Other matching documents may not be shown/)).toBeTruthy()
})

it('does not claim an exhaustive total when the limit was not reached', () => {
  render(<SearchResultsSummary total={1} shown={1} tookMs={8} />)
  expect(screen.getByText(/1 ranked document in the current candidate set/)).toBeTruthy()
  expect(screen.queryByText(/candidate limit was reached/)).toBeNull()
})
