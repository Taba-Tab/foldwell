/** What a changed plan brings and takes, item by item */
export function DifferenceList({ items }: { items: { code: string; name: string; old: number; new: number }[] }) {
  if (!items.length) return <p>The same pieces as before, only in other places.</p>
  return (
    <table className="difference-table">
      <thead><tr><th scope="col">Piece</th><th scope="col">Before</th><th scope="col">Now</th></tr></thead>
      <tbody>{items.map((item) => <tr key={item.code} className={item.new > item.old ? 'is-more' : 'is-less'}><th scope="row">{item.name}</th><td className="numbers">{item.old}</td><td className="numbers">{item.new}</td></tr>)}</tbody>
    </table>
  )
}
