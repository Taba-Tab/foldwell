import type { ReactNode } from 'react'

import { ApiError, type Problem } from '@/api/client'

/** What went wrong and what to do next. The number helps to find the request in the log. */
export function ProblemNote({ problem, children }: { problem: Problem; children?: ReactNode }) {
  return (
    <div className="notice notice-act" role="alert">
      <p>{problem.message}</p>
      {children}
      {problem.number && <p className="fine">Request {problem.number}</p>}
    </div>
  )
}

export const problemOf = (error: unknown): Problem =>
  error instanceof ApiError ? error.problem : { code: 'unexpected', message: 'That did not work. Please try again.', fields: {}, number: '' }
