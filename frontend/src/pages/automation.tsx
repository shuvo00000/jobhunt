import { Pause, Pencil, Play, Plus } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { RunRow } from '@/components/agent-runs'
import { Approvals } from '@/components/approvals'
import { Failed, Loading, PageHeader } from '@/components/common'
import { ScheduleDialog } from '@/components/schedule-dialog'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Switch } from '@/components/ui/switch'
import { api, type AgentInfo, type AgentRun, type Automation, type Schedule } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { useAgentRuns, useApi, useChange } from '@/lib/hooks'

const BLANK: Schedule = {
  id: 0, name: '', workflow: 'daily', search_id: null, repeat: 'weekdays', at: '08:00', every_hours: 6, enabled: true, last_run_at: null, next_run_at: null,
  options: { suggest: 5, min_score: 60, min_salary: null, ai_reviews: 3 },
}

export function AutomationPage() {
  const { data, error, refetch } = useApi<Automation>('/automation')
  const { data: agents } = useApi<AgentInfo[]>('/agents')
  const runs = useAgentRuns(20)
  const [editing, setEditing] = useState<Schedule | null>(null)
  const pause = useChange((paused: boolean) => api('/automation', 'PUT', { paused }))
  if (error) return <Failed error={error} retry={refetch} />
  if (!data) return <Loading />
  return (
    <>
      <PageHeader title="Automation Centre" description="Agents search, check and draft for you. They never apply, send anything or change an application without asking.">
        <Button variant={data.paused ? 'default' : 'outline'} disabled={pause.isPending} onClick={() => pause.mutate(!data.paused)}>
          {data.paused ? <Play /> : <Pause />} {data.paused ? 'Resume automation' : 'Pause automation'}
        </Button>
      </PageHeader>
      {data.paused && <p role="status" className="rounded-xl bg-amber-500/15 p-4 text-sm text-amber-900 dark:text-amber-200">Automation is paused. Nothing starts by itself. You can still run a schedule yourself.</p>}
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Section title="Waiting for you"><Approvals /></Section>
        <Section title="Schedules" action={<Button size="sm" variant="outline" onClick={() => setEditing(BLANK)}><Plus /> New schedule</Button>}>
          {data.schedules.length ? <ul className="divide-y">{data.schedules.map((item) => <ScheduleRow key={item.id} item={item} paused={data.paused} edit={() => setEditing(item)} />)}</ul>
            : <p className="text-sm text-muted-foreground">No schedules yet.</p>}
        </Section>
        <Section title="History">
          {runs?.length ? <ul className="divide-y">{runs.map((run: AgentRun) => <RunRow key={run.id} run={run} />)}</ul>
            : <p className="text-sm text-muted-foreground">Nothing has run yet. Press Run now on a schedule to try it.</p>}
        </Section>
        <Section title="The agents">
          <ul className="space-y-4">
            {agents?.map((agent) => (
              <li key={agent.name} className="text-sm">
                <h3 className="font-medium">{agent.title}</h3>
                <p>{agent.responsibility}</p>
                {agent.asks_first && <p className="text-muted-foreground">Needs your approval: {agent.asks_first.charAt(0).toLowerCase() + agent.asks_first.slice(1)}</p>}
                <details className="mt-1 text-xs text-muted-foreground"><summary className="cursor-pointer">What it can do</summary><ul className="mt-1 list-disc space-y-0.5 pl-4">{agent.tools.map((tool) => <li key={tool}>{tool}</li>)}</ul></details>
              </li>
            ))}
          </ul>
        </Section>
      </div>
      {editing && <ScheduleDialog schedule={editing} isNew={!editing.id} onClose={() => setEditing(null)} />}
    </>
  )
}

function ScheduleRow({ item, paused, edit }: { item: Schedule; paused: boolean; edit: () => void }) {
  const { id, last_run_at, next_run_at, ...body } = item
  const toggle = useChange((enabled: boolean) => api(`/automation/schedules/${id}`, 'PUT', { ...body, enabled }))
  const run = useChange(() => api<AgentRun>(`/automation/schedules/${id}/run`, 'POST'), { done: 'Started. Follow it under History.' })
  const when = { daily: `Every day at ${item.at}`, weekdays: `Monday to Friday at ${item.at}`, weekly: `Every Monday at ${item.at}`, hours: `Every ${item.every_hours} ${item.every_hours === 1 ? 'hour' : 'hours'}` }[item.repeat]
  return (
    <li className="space-y-2 py-3 text-sm first:pt-0 last:pb-0">
      <div className="flex items-start justify-between gap-3">
        <div><h3 className="font-medium">{item.name}</h3>
          <p className="text-muted-foreground">{when} · {{ daily: 'search and suggest', follow_ups: 'check applications', strategy: 'weekly review' }[item.workflow]}</p>
          <p className="text-xs text-muted-foreground">Last: {last_run_at ? formatDateTime(last_run_at) : 'not yet'} · Next: {paused ? 'paused' : next_run_at ? formatDateTime(next_run_at) : 'switched off'}</p>
        </div>
        <Switch checked={item.enabled} disabled={toggle.isPending} aria-label={`Run ${item.name} on schedule`} onCheckedChange={(enabled) => toggle.mutate(enabled)} />
      </div>
      <div className="flex gap-2">
        <Button size="sm" variant="secondary" disabled={run.isPending} onClick={() => run.mutate(undefined)}><Play /> Run now</Button>
        <Button size="sm" variant="ghost" onClick={edit}><Pencil /> Edit</Button>
      </div>
    </li>
  )
}

const Section = ({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) => (
  <Card><CardHeader><CardTitle><h2>{title}</h2></CardTitle>{action && <CardAction>{action}</CardAction>}</CardHeader><CardContent>{children}</CardContent></Card>
)
