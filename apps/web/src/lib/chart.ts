/** Bar geometry for a chart of whole-number values, scaled to the largest, in the same way the printed paper scales it. */
export function barHeights(values: number[], plot: number): number[] {
  const top = Math.max(...values)
  return values.map((value) => (top > 0 ? (plot * value) / top : 0))
}
