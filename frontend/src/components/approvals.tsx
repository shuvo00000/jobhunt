import { useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { api, jobPath, type AIStatus, type Approval } from '@/lib/api'
import { useApi, useChange } from '@/lib/hooks'

/** Everything the agents are waiting for you to answer. */
export function Approvals({ limit }: { limit?: number }) {
  const { data } = useApi<Approval[]>('/approvals')
  if (!data?.length) return <p className="text-sm text-muted-foreground">Nothing is waiting for you. When an agent wants to change something, it asks here.</p>
  const shown = limit ? data.slice(0, limit) : data
  return (
    <>
      <ul className="divide-y">{shown.map((item) => <Question key={item.id} item={item} />)}</ul>
      {shown.length < data.length && <p className="mt-3 text-sm"><Link className="text-primary hover:underline" to="/automation">See all {data.length}</Link></p>}
    </>
  )
}

function Question({ item }: { item: Approval }) {
  const client = useQueryClient()
  const { data: ai } = useApi<AIStatus>('/ai/status')
  const answer = useChange((body: { approve: boolean; prepare?: boolean }) => api<Approval>(`/approvals/${item.id}`, 'POST', { ...body, use_ai: !!ai?.ready }), {
    onSuccess: (result) => {
      client.setQueryData<Approval[]>(['/approvals'], (items) => items?.filter((other) => other.id !== item.id))
      if (result.status === 'expired') toast.info('This job had already moved on, so nothing was changed')
      else if (result.status === 'approved') toast.success(item.kind === 'continue' ? 'Going on' : 'Done')
    },
  })
  const yes = { shortlist: 'Shortlist', follow_up: 'Plan it for today', interview: 'Make a practice interview', continue: 'Go on anyway' }[item.kind]
  return (
    <li className="space-y-2 py-3 first:pt-0 last:pb-0">
      <div>
        <p className="font-medium">{item.job_uid ? <Link className="hover:text-primary hover:underline" to={jobPath(item.job_uid)}>{item.title}</Link> : item.title}</p>
        <p className="text-sm text-muted-foreground">{item.reason}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" disabled={answer.isPending} onClick={() => answer.mutate({ approve: true })}>{yes}</Button>
        {item.kind === 'shortlist' && <Button size="sm" variant="secondary" disabled={answer.isPending} onClick={() => answer.mutate({ approve: true, prepare: true })}>Shortlist and draft documents</Button>}
        <Button size="sm" variant="ghost" disabled={answer.isPending} onClick={() => answer.mutate({ approve: false })}>No</Button>
      </div>
    </li>
  )
}
