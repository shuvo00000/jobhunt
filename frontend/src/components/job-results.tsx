import type { ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Failed, Loading } from '@/components/common'
import { JobCard } from '@/components/job-card'
import { Button } from '@/components/ui/button'
import type { JobPage } from '@/lib/api'
import { useApi } from '@/lib/hooks'

/** A page of jobs. The page number lives in the address, so Back works. */
export function JobResults({ filters, empty }: { filters: Record<string, string>; empty: ReactNode }) {
  const [params, setParams] = useSearchParams()
  const page = Number(params.get('page')) || 1
  const { data, error, refetch, isPlaceholderData } = useApi<JobPage>(`/jobs?${new URLSearchParams({ ...filters, page: String(page) })}`, { keep: true })
  if (error) return <Failed error={error} retry={refetch} />
  if (!data) return <Loading />
  const pages = Math.max(1, Math.ceil(data.total / data.page_size))
  const go = (next: number) => {
    params.set('page', String(next))
    setParams(params)
    window.scrollTo(0, 0)
  }
  if (!data.items.length) return page > 1 ? <Button variant="outline" onClick={() => go(1)}>Back to the first page</Button> : empty
  return (
    <div className={isPlaceholderData ? 'opacity-60 transition-opacity' : undefined}>
      <p className="mb-3 text-sm text-muted-foreground" aria-live="polite">{data.total} {data.total === 1 ? 'job' : 'jobs'}</p>
      <div className="space-y-3">{data.items.map((job) => <JobCard key={job.uid} job={job} />)}</div>
      {pages > 1 && (
        <nav aria-label="Pages" className="mt-5 flex items-center justify-center gap-3 text-sm">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => go(page - 1)}>Previous</Button>
          <span>Page {page} of {pages}</span>
          <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => go(page + 1)}>Next</Button>
        </nav>
      )}
    </div>
  )
}
