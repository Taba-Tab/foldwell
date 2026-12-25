/** One number against its limit. The words say it too, so nobody has to read it from the length or the colour. */

interface Props { value: number; label: string; words: string; tone?: 'usual' | 'act' }

export const Meter = ({ value, label, words, tone = 'usual' }: Props) => (
  <div className={`meter meter-${tone}`}>
    <p><span>{label}</span> <b className="numbers">{words}</b></p>
    <div role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.min(100, value)} aria-valuetext={words}><i style={{ width: `${Math.min(100, value)}%` }} /></div>
  </div>
)
