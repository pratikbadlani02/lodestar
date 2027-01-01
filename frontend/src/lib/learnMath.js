export function compound({ years, growth, fee, inflation }) {
  return Array.from({ length: years + 1 }, (_, year) => {
    const gross = 10000 * (1 + growth / 100) ** year
    const net = gross * (1 - fee / 100) ** year
    return { year, gross, net, real: net / (1 + inflation / 100) ** year }
  })
}

export function recovery(loss) {
  return loss === 100 ? null : 100 * loss / (100 - loss)
}

export function exposure(direct, fundWeight) {
  return direct + (100 - direct) * fundWeight / 100
}