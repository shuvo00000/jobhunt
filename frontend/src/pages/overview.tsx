import { CalendarClock, Inbox, Search, UserRound } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Empty, Failed, Loading, PageHeader } from '@/components/common'
import { JobCard } from '@/components/job-card'
import { RunRow } from '@/components/agent-runs'
import { Approvals } from '@/components/approvals'
import { SetupGuide } from '@/components/setup-guide'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { WeeklyChart } from '@/components/weekly-chart'
import { applicationPath, jobPath, type Dashboard, type DatedItem } from '@/lib/api'
import { capitalise, formatDate, formatDateTime } from '@/lib/format'
import { useApi } from '@/lib/hooks'

const METRICS: [string, string, string][] = [
  ['discovered', 'Jobs discovered', '/jobs?view=all'], ['new', 'New this week', '/jobs'], ['shortlisted', 'Shortlisted', '/applications'],
  ['submitted', 'Applications sent', '/applications'], ['assessment', 'Assessments', '/applications'], ['interview', 'Interviews', '/applications'],
  ['offer', 'Offers', '/applications'], ['rejected', 'Rejections', '/applications'], ['follow_ups', 'Follow-ups due', '/applications'],
]

export default function OverviewPage() {
  const { data, error, refetch } = useApi<Dashboard>('/dashboard')
  if (error) return <Failed error={error} retry={refetch} />
  if (!data) return <Loading />
  if (!data.metrics.discovered) return <Welcome />
  const most = Math.max(1, ...data.pipeline.map((item) => item.count))
  return (
    <>
      <PageHeader title="Overview" description={data.summary}>
        <Button asChild><Link to="/jobs"><Search /> Discover jobs</Link></Button>
      </PageHeader>

      <SetupGuide />

      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
        {METRICS.map(([key, label, to]) => (
          <li key={key}>
            <Link to={to} className="block rounded-xl border bg-card p-4 transition-colors hover:border-primary/50">
              <span className="block text-sm text-muted-foreground">{label}</span>{' '}
              <span className="mt-1 block text-2xl font-semibold">{data.metrics[key]}</span>
            </Link>
          </li>
        ))}
      </ul>

      {data.approvals > 0 && <Section title={`Waiting for you (${data.approvals})`}><Approvals limit={3} /></Section>}

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Needs attention">
          {data.attention.length ? <DatedList items={data.attention} /> : <Quiet>Nothing is overdue.</Quiet>}
        </Section>
        <Section title="Next 14 days">
          {data.upcoming.length ? <DatedList items={data.upcoming} /> : <Quiet>No deadlines, interviews or follow-ups in the next two weeks.</Quiet>}
        </Section>
        <Section title="Application pipeline">
          <ul className="space-y-2">
            {data.pipeline.map(({ stage, count }) => (
              <li key={stage} className="grid grid-cols-[6rem_1fr_2rem] items-center gap-3 text-sm">
                <span className="text-muted-foreground">{capitalise(stage)}</span>
                <span className="h-2 rounded-full bg-muted"><span className="block h-2 rounded-full bg-chart-1" style={{ width: `${(count / most) * 100}%` }} /></span>
                <span className="text-right tabular-nums">{count}</span>
              </li>
            ))}
          </ul>
        </Section>
        <Section title="Applications sent each week"><ActivityChart data={data.activity} /></Section>
      </div>

      <Section title="Recommended for you" action={<Link className="text-sm text-primary hover:underline" to="/recommended">See all</Link>}>
        {data.recommended.length
          ? <div className="space-y-3">{data.recommended.map((job) => <JobCard key={job.uid} job={job} />)}</div>
          : data.has_profile
            ? <Quiet>No new job has enough information to be ranked yet.</Quiet>
            : <Empty icon={UserRound} title="Tell JobHunt what you are looking for" action={<Button asChild><Link to="/profile">Set up my profile</Link></Button>}>
                Add your skills, projects and target titles, and jobs are ranked with an explanation for every point.
              </Empty>}
      </Section>

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Latest jobs" action={<Link className="text-sm text-primary hover:underline" to="/jobs">See all</Link>}>
          {data.recent.length
            ? <ul className="divide-y">{data.recent.map((job) => (
                <li key={job.uid} className="py-2.5 text-sm">
                  <Link to={jobPath(job.uid)} className="font-medium hover:text-primary hover:underline">{job.title}</Link>
                  <p className="text-muted-foreground">{[job.company, job.location].filter(Boolean).join(' · ')}</p>
                </li>))}</ul>
            : <Quiet>You have reviewed every job.</Quiet>}
        </Section>
        <Section title="Recent agent activity" action={<Link className="text-sm text-primary hover:underline" to="/automation">Automation Centre</Link>}>
          {data.agent_runs.length ? <ul className="divide-y">{data.agent_runs.map((run) => <RunRow key={run.id} run={run} />)}</ul>
            : <Quiet>The agents have not run yet. Switch on a schedule to have them search for you.</Quiet>}
        </Section>
      </div>
    </>
  )
}

function Welcome() {
  return (
    <>
      <PageHeader title="Welcome to JobHunt" description="These steps take about five minutes. Everything stays on this computer." />
      <SetupGuide />
      <p className="text-sm text-muted-foreground">Already applied somewhere? <Link className="text-primary underline" to="/applications">Add that application</Link> now.</p>
    </>
  )
}

function Section({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <Card>
      <CardHeader><CardTitle><h2>{title}</h2></CardTitle>{action && <CardAction>{action}</CardAction>}</CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  )
}

const Quiet = ({ children }: { children: ReactNode }) => (
  <p className="flex items-center gap-2 text-sm text-muted-foreground"><Inbox className="size-4" aria-hidden />{children}</p>
)

function DatedList({ items }: { items: DatedItem[] }) {
  return (
    <ul className="divide-y">
      {items.map((item) => (
        <li key={`${item.uid}-${item.kind}-${item.date}-${item.text}`} className="flex gap-3 py-2.5 text-sm">
          <CalendarClock className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
          <div className="min-w-0">
            <DatedLink item={item} />
            <p className="text-muted-foreground">{item.text} · {item.kind === 'interview' ? formatDateTime(item.date) : formatDate(item.date)}</p>
          </div>
        </li>
      ))}
    </ul>
  )
}

/** The job page works for every item. It links on to the application when there is one. */
const DatedLink = ({ item }: { item: DatedItem }) => (
  <Link to={item.kind === 'deadline' ? jobPath(item.uid) : applicationPath(item.uid)} className="font-medium hover:text-primary hover:underline">
    {item.title}{item.company && ` at ${item.company}`}
  </Link>
)

function ActivityChart({ data }: { data: Dashboard['activity'] }) {
  return data.some((week) => week.applications) ? <WeeklyChart data={data} /> : <Quiet>Your sent applications will be charted here.</Quiet>
}
