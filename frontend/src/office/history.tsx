/** What has happened, the newest first: who, when, the old value and the new one. */

import type { ReactNode } from 'react'

import type { Change, TextVersion } from '@/api/company'
import { momentText } from '@/api/orders'

export const HistoryList = ({ lines, about }: { lines: Change[]; about?: (line: number) => ReactNode }) => (
  <ol className="history">
    {lines.map((line, i) => (
      <li key={`${line.at}${line.action}${i}`}>
        <span className="numbers">{momentText(line.at)}</span>
        <p><b>{line.actor}</b> {about?.(i)}<What line={line} /></p>
      </li>
    ))}
  </ol>
)

/** Everything that a text has said before. The original words are always the last entry. */
export const VersionList = ({ versions, isPicture = false, onUse }: { versions: TextVersion[]; isPicture?: boolean; onUse: (value: string) => void }) => (
  <ol className="versions">
    {versions.map(({ value, at, by }, i) => (
      <li key={at ?? 'original'}>
        <span className="fine">{at ? `${momentText(at)}, ${by}` : 'The original'}{i === 0 && ', on the website now'}</span>
        {isPicture ? (value ? <img src={`/api/files/${value}`} alt="" width={240} height={135} /> : <p>The paper model</p>) : <blockquote>{value}</blockquote>}
        <button type="button" className="text-button" onClick={() => onUse(value)}>Use this one</button>
      </li>
    ))}
  </ol>
)

const What = ({ line: { action, old, new: now } }: { line: Change }) =>
  action === 'note' ? <>wrote: “{now}”</>
    : <><span className="action">{action}</span>{old && now ? <>: <del>{old}</del> → {now}</> : (now || old) && `: ${now || old}`}</>
