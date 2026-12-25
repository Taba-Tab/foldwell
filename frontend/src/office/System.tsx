/** Is everything running? One line for each part, and the work that needs somebody. */

import { post } from '@/api/client'
import type { SystemPage } from '@/api/company'
import { momentText } from '@/api/orders'
import { ProblemNote, problemOf } from '@/components/Notice'
import { State } from '@/components/State'
import { Loaded, useRead, useSend } from '@/components/data'
import './settings.css'

import { PageHead } from './Shell'

export function System() {
  const found = useRead<SystemPage>('/office/system', { every: 20_000 })
  const again = useSend((id: number) => post(`/office/system/jobs/${id}/again`, {}))
  return (
    <>
      <PageHead title="System" lead="The page looks again every 20 seconds." />
      <Loaded from={found}>
        {({ parts, backup_at, failed, errors }) => {
          const open = parts.filter(({ tone }) => tone === 'act').length + (failed.length > 0 ? 1 : 0)
          return (
            <>
              <p className={`notice ${open > 0 ? 'notice-act' : 'notice-ok'}`} role="status">{open === 0 ? 'Everything works.' : open === 1 ? 'One thing needs somebody.' : `${open} things need somebody.`}</p>
              <table className="list-table system-table">
                <thead><tr><th scope="col">Part</th><th scope="col">State</th><th scope="col">Details</th></tr></thead>
                <tbody>
                  {parts.map(({ name, tone, words, text }) => (
                    <tr key={name}><th scope="row">{name}</th><td data-name="State"><State tone={tone}>{words}{name === 'Backup' && backup_at && ` ${momentText(backup_at)}`}</State></td><td data-name="Details">{text}</td></tr>
                  ))}
                </tbody>
              </table>
              <section className="settings-history" aria-labelledby="failed">
                <h2 id="failed">Work that failed</h2>
                {again.error && <ProblemNote problem={problemOf(again.error)} />}
                {failed.length === 0 ? <p className="fine">Nothing. A job that fails starts again by itself, up to five times. After that it waits here.</p> : (
                  <table className="list-table system-table">
                    <thead><tr><th scope="col">Job</th><th scope="col">Reason</th><th scope="col">Given up</th><td /></tr></thead>
                    <tbody>
                      {failed.map(({ id, name, at, tries, reason }) => (
                        <tr key={id}><th scope="row">{name}<span>{tries} tries</span></th><td data-name="Reason">{reason}</td><td data-name="Given up">{at && momentText(at)}</td>
                          <td className="is-number"><button type="button" className="text-button" disabled={again.isPending} onClick={() => again.mutate(id)}>Try again<span className="hidden">: {name}</span></button></td></tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </section>
              <section className="settings-history" aria-labelledby="errors">
                <h2 id="errors">Unexpected errors</h2>
                {errors.length === 0 ? <p className="fine">None. When something breaks, the visitor sees a number, and the same number stands here and in the log.</p> : (
                  <table className="list-table system-table">
                    <thead><tr><th scope="col">Number</th><th scope="col">When</th><th scope="col">Where</th><th scope="col">Kind</th></tr></thead>
                    <tbody>{errors.map(({ number, at, method, route, kind }) => <tr key={number + at}><th scope="row"><code>{number}</code></th><td data-name="When">{momentText(at)}</td><td data-name="Where"><code>{method} {route}</code></td><td data-name="Kind">{kind}</td></tr>)}</tbody>
                  </table>
                )}
              </section>
            </>
          )
        }}
      </Loaded>
    </>
  )
}
