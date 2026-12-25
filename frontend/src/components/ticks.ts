/** Round numbers for the axis of a chart, from below the lowest value to above the highest. Zero is always one of them. */
export function niceTicks(low: number, high: number, most = 5): number[] {
  const bottom = Math.min(0, low)
  const top = Math.max(0, high)
  if (bottom === top) return [0, 1]
  const rough = (top - bottom) / most
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = ([1, 2, 2.5, 5, 10].find((one) => one * power >= rough) ?? 10) * power
  const first = Math.floor(bottom / step)
  return Array.from({ length: Math.ceil(top / step) - first + 1 }, (_, index) => (first + index) * step)
}
