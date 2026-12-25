/** What has happened, the newest first: who, when, the old value and the new one. */

import type { ReactNode } from 'react'

import type { Change } from '@/api/company'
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

const What = ({ line: { action, old, new: now } }: { line: Change }) =>
  action === 'note' ? <>wrote: “{now}”</>
    : <><span className="action">{action}</span>{old && now ? <>: <del>{old}</del> → {now}</> : (now || old) && `: ${now || old}`}</>
