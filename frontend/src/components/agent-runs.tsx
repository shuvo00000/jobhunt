import { Ban, CircleAlert, CircleCheck, CircleX, Clock, Hand, LoaderCircle, RotateCcw } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { api, jobPath, type AgentRun, type AgentRunDetail } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { useChange, useRunDetail } from '@/lib/hooks'

const LOOK = {
  queued: [Clock, 'text-muted-foreground', 'Waiting for its turn'], running: [LoaderCircle, 'animate-spin text-primary', 'Working'],
  cancelling: [LoaderCircle, 'animate-spin text-muted-foreground', 'Stopping'], waiting: [Hand, 'text-amber-600 dark:text-amber-400', 'Waiting for your answer'],
  succeeded: [CircleCheck, 'text-emerald-600 dark:text-emerald-400', 'Finished'], partial: [CircleAlert, 'text-amber-600 dark:text-amber-400', 'Finished with problems'],
  failed: [CircleX, 'text-destructive', 'Failed'], cancelled: [Ban, 'text-muted-foreground', 'Stopped'],
} as const
const TRIGGERS = { manual: 'started by you', schedule: 'on schedule', approval: 'after your approval' }
const AGENTS: Record<string, string> = { discovery: 'Job Discovery', sponsorship: 'Sponsorship Intelligence', analysis: 'Job Analysis', preparation: 'Application Preparation', management: 'Application Management', interview: 'Interview Preparation', strategy: 'Job Search Strategy' }

export const isActive = (run: AgentRun) => ['queued', 'running', 'cancelling'].includes(run.status)

export function RunRow({ run }: { run: AgentRun }) {
  const [open, setOpen] = useState(false)
  const [Icon, style, words] = LOOK[run.status]
  return (
    <li className="py-3 first:pt-0 last:pb-0">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full gap-3 rounded-md text-left text-sm hover:text-primary">
        <Icon className={`mt-0.5 size-4 shrink-0 ${style}`} aria-hidden />
        <span className="min-w-0">
          <span className="font-medium">{run.title}</span>
          <span className="block text-muted-foreground">{words}{run.summary && `: ${run.summary}`}</span>
          <span className="block text-xs text-muted-foreground">{formatDateTime(run.started_at ?? run.created_at)} · {TRIGGERS[run.trigger]}</span>
        </span>
      </button>
      {open && <Detail run={run} />}
    </li>
  )
}

function Detail({ run }: { run: AgentRun }) {
  const { data } = useRunDetail(run.id)
  const act = useChange((what: 'cancel' | 'retry') => api<AgentRunDetail>(`/agents/executions/${run.id}/${what}`, 'POST'))
  if (!data) return <p className="mt-2 pl-7 text-sm text-muted-foreground">Loading</p>
  const finished = ['succeeded', 'partial', 'failed', 'cancelled'].includes(data.status)
  return (
    <div className="mt-3 space-y-3 pl-7 text-sm">
      {data.problems.length > 0 && <ul className="list-disc space-y-1 pl-4 text-amber-800 dark:text-amber-300">{data.problems.map((text) => <li key={text}>{text}</li>)}</ul>}
      <ol className="space-y-3">
        {data.steps.map((step) => (
          <li key={step.id} className="border-l-2 pl-3">
            <p><span className="font-medium">{AGENTS[step.agent] ?? step.agent} Agent</span> <span className="text-muted-foreground">{{ running: 'working', succeeded: 'done', failed: 'did not work' }[step.status] ?? step.status}{step.attempts > 1 && ` after ${step.attempts} attempts`}</span></p>
            {step.error && <p className="text-muted-foreground">{step.error}</p>}
            {step.log.length > 0 && <ul className="mt-1 space-y-0.5 text-xs text-muted-foreground">{step.log.map((line, index) => <li key={index}><span className="tabular-nums">{line.at.slice(11)}</span> {line.text}</li>)}</ul>}
          </li>
        ))}
      </ol>
      <div className="flex flex-wrap items-center gap-2">
        {data.documents.map((id, index) => <Button key={id} asChild size="sm" variant="secondary"><Link to={`/documents/${id}`}>Open {index ? 'letter' : 'CV'} draft</Link></Button>)}
        {data.practice_id && <Button asChild size="sm" variant="secondary"><Link to={`/interviews/${data.practice_id}`}>Start the interview</Link></Button>}
        {data.job_uid && <Button asChild size="sm" variant="outline"><Link to={jobPath(data.job_uid)}>Open job</Link></Button>}
        {!finished && data.status !== 'cancelling' && <Button size="sm" variant="outline" disabled={act.isPending} onClick={() => act.mutate('cancel')}><Ban /> Stop</Button>}
        {['partial', 'failed', 'cancelled'].includes(data.status) && <Button size="sm" variant="outline" disabled={act.isPending} onClick={() => act.mutate('retry')}><RotateCcw /> Try again</Button>}
      </div>
    </div>
  )
}
