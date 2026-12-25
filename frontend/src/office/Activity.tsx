/** Everything that somebody has changed, the newest first. */

import { Link } from 'react-router'

import type { ActivityPage } from '@/api/company'
import { Loaded, useRead } from '@/components/data'

import { PageHead, Pages } from './Shell'
import { Chips, NothingFits, Picker, SearchField, useFilters } from './filters'
import { HistoryList } from './history'

export function Activity() {
  const { values: { area, actor, text }, query, ask, clear } = useFilters('area', 'actor', 'text')
  const found = useRead<ActivityPage>(`/office/activity?${query}`, { keeps: true })
  return (
    <>
      <PageHead title="Activity" lead="Who changed what, with the old and the new value. Nobody can edit or delete a line of this list." />
      <Loaded from={found}>
        {({ lines, areas, actors, page, pages }) => (
          <>
            <div className="filters">
              <SearchField label="Search the activity" placeholder="A word or a value" value={text} onSearch={(next) => ask({ text: next })} />
              <Picker label="Who" value={actor} options={[['', 'Everybody'], ...actors.map((name) => [name, name] as const)]} onChoose={(next) => ask({ actor: next })} />
              <Chips label="What" value={area} options={[['', 'Everything'], ...areas]} onChoose={(next) => ask({ area: next })} />
            </div>
            {lines.length > 0 ? <HistoryList lines={lines} about={(i) => <About {...lines[i]!} />} /> : <NothingFits onClear={clear}>Nothing fits.</NothingFits>}
            <Pages page={page} pages={pages} onPage={(next) => ask({ page: String(next) })} />
          </>
        )}
      </Loaded>
    </>
  )
}

const About = ({ name, link }: { name: string; link: string }) => (name ? <>{link ? <Link to={link}>{name}</Link> : name}, </> : null)
