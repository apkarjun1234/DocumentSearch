import { sameValues } from '../compare'

describe('sameValues', () => {
  test('returns true for equal arrays', () => {
    expect(sameValues(['a', 'b'], ['a', 'b'])).toBe(true)
  })

  test('returns false for different arrays', () => {
    expect(sameValues(['a', 'b'], ['a', 'c'])).toBe(false)
  })

  test('returns false for different lengths', () => {
    expect(sameValues(['a', 'b', 'c'], ['a', 'b'])).toBe(false)
  })
})