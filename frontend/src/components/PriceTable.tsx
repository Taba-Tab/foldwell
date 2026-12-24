import { type Price, dollars, plainDollars } from '@/api/plans'

/** Every line with its rule. The lines add up to the total, because the server rounds each line first. */
export function PriceTable({ price }: { price: Price }) {
  return (
    <table className="price-table">
      <caption className="hidden">Every line of the price</caption>
      <thead className="hidden"><tr><th scope="col">What</th><th scope="col">Amount</th></tr></thead>
      <tbody>
        {price.lines.map((line) => (
          <tr key={`${line.kind}-${line.code}`}>
            <th scope="row">
              {line.name}
              {line.kind === 'item' && <span className="numbers times"> {line.quantity} × {plainDollars(line.unit_price)}</span>}
              {line.rule && <small>{line.rule}</small>}
            </th>
            <td className="numbers">{dollars(line.amount)}</td>
          </tr>
        ))}
      </tbody>
      <tfoot><tr><th scope="row">Total, with tax</th><td className="numbers">{dollars(price.total)}</td></tr></tfoot>
    </table>
  )
}
