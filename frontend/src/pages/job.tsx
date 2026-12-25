import { ArrowLeft, CircleAlert, ExternalLink, MessageCircle, RefreshCw, X } from 'lucide-react'
import { AIReviewCard } from '@/components/ai-review'
import { JobDocuments } from '@/components/documents'
import { AsksCard } from '@/components/job-asks'
import { useNavigate, useParams } from 'react-router-dom'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'
import { MatchBadge, SponsorshipBadge } from '@/components/badges'
import { Failed, Loading } from '@/components/common'
import { JobActions } from '@/components/job-card'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { api, jobPath, type JobDetail, type Match } from '@/lib/api'
import { capitalise, formatDate, formatDateTime, sourceName } from '@/lib/format'
import { useApi, useChange } from '@/lib/hooks'

export function JobPage() {
  const { uid = '' } = useParams()
  const navigate = useNavigate()
  const { data: job, error, refetch } = useApi<JobDetail>(jobPath(uid))
  if (error) return <Failed error={error} retry={refetch} />
  if (!job) return <Loading />
  const facts: [string, string][] = [
    ['Salary', job.salary || 'Not stated'], ['Level', job.level ? capitalise(job.level) : 'Not stated'],
    ['Work mode', job.work_mode ? capitalise(job.work_mode) : 'Not stated'], ['Contract', job.employment_type ? capitalise(job.employment_type) : 'Not stated'],
    ['Posted', formatDate(job.posted) || 'Not stated'], ['Closes', formatDate(job.closes) || 'Not stated'],
    ['Source', sourceName(job.source)], ['Last seen on the board', formatDateTime(job.last_seen_at ?? job.first_seen)],
  ]
  return (
    <>
      <Button variant="ghost" size="sm" onClick={() => (window.history.length > 1 ? navigate(-1) : navigate('/jobs'))}><ArrowLeft /> Back</Button>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{job.title}</h1>
          <p className="mt-1 text-muted-foreground">{[job.company || 'Unnamed employer', job.location].filter(Boolean).join(' · ')}</p>
          <div className="mt-3 flex flex-wrap gap-1.5"><MatchBadge match={job.match} /><SponsorshipBadge sponsorship={job.sponsorship} licence={job.licence} /></div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <JobActions job={job} />
          <Button asChild variant="outline"><Link to={`/assistant?job=${encodeURIComponent(job.uid)}`}><MessageCircle /> Ask about this job</Link></Button>
          {job.url && <Button asChild><a href={job.url} target="_blank" rel="noreferrer noopener">Open advert <ExternalLink /></a></Button>}
        </div>
      </header>
      {job.hidden_reason && <p className="flex gap-2 rounded-xl border bg-card p-4 text-sm"><CircleAlert className="size-4 shrink-0" aria-hidden />Hidden by your filters: {job.hidden_reason}</p>}

      <div className="grid items-start gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="order-2 min-w-0 space-y-6 lg:order-1">
        <AIReviewCard job={job} />
        <AsksCard job={job} />
        <JobDocuments uid={job.uid} canWrite={!!job.match} />
        <Card>
          <CardHeader><CardTitle><h2>Advert</h2></CardTitle></CardHeader>
          <CardContent className="space-y-4">
            {!job.full_text && <p className="rounded-lg bg-amber-500/15 p-3 text-amber-900 dark:text-amber-300">Only the start of this advert was available. Open the full page before you decide.</p>}
            <p className="leading-relaxed break-words whitespace-pre-line">{job.description || 'No description was provided.'}</p>
          </CardContent>
        </Card>
        </div>
        <div className="order-1 space-y-6 lg:order-2">
          <Suitability match={job.match} />
          <SponsorshipCard job={job} />
          {job.ai_score && (
            <Card><CardHeader><CardTitle><h2>Command line AI score</h2></CardTitle></CardHeader>
              <CardContent><p className="font-medium">{job.ai_score}/10</p><p className="text-muted-foreground">{job.ai_verdict}</p></CardContent></Card>
          )}
          <Card>
            <CardHeader><CardTitle><h2>Facts</h2></CardTitle></CardHeader>
            <CardContent><dl className="space-y-2">{facts.map(([name, value]) => (
              <div key={name} className="flex justify-between gap-4"><dt className="text-muted-foreground">{name}</dt><dd className="text-right">{value}</dd></div>))}</dl></CardContent>
          </Card>
        </div>
      </div>
    </>
  )
}

export function Suitability({ match }: { match: Match | null }) {
  return (
    <Card>
      <CardHeader><CardTitle><h2>Suitability</h2></CardTitle></CardHeader>
      <CardContent className="space-y-4">
        {!match ? (
          <p className="text-muted-foreground"><Link to="/profile" className="text-primary underline">Set up your profile</Link> to see how this job compares.</p>
        ) : (
          <>
            <p>
              <span className="text-3xl font-semibold">{match.score ?? '–'}</span>{match.score !== null && <span className="text-muted-foreground"> / 100</span>}
              <span className="mt-1 block text-xs text-muted-foreground">
                {match.score === null ? 'There is too little information for a fair score. ' : ''}{match.coverage === 100 ? 'Every part could be judged.' : `Based on ${match.coverage}% of the scoring weight. The rest could not be judged.`}
              </span>
            </p>
            {match.blockers.map((text) => <p key={text} className="flex gap-2 rounded-lg bg-red-500/12 p-3 text-red-800 dark:text-red-300"><X className="mt-0.5 size-4 shrink-0" aria-hidden />{text} The score is capped at 20.</p>)}
            <ul className="space-y-3">
              {match.parts.map((part) => (
                <li key={part.key}>
                  <div className="flex justify-between"><span className="font-medium">{part.label} <span className="font-normal text-muted-foreground">(weight {part.weight})</span></span>
                    <span className="tabular-nums">{part.score === null ? 'Not judged' : `${part.score}%`}</span></div>
                  {part.score !== null && <div className="my-1 h-1.5 rounded-full bg-muted"><div className="h-1.5 rounded-full bg-chart-1" style={{ width: `${part.score}%` }} /></div>}
                  <p className="text-xs text-muted-foreground">{part.detail}</p>
                </li>
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  )
}

function SponsorshipCard({ job }: { job: JobDetail }) {
  const detail = job.sponsorship_detail
  const check = useChange(() => api<{ problems: string[] }>(`${jobPath(job.uid)}/sponsorship-check`, 'POST'), {
    onSuccess: ({ problems }) => (problems.length ? toast.warning(problems.join(' ')) : toast.success('Sponsorship checked again')),
  })
  return (
    <Card>
      <CardHeader><CardTitle><h2>Visa sponsorship</h2></CardTitle></CardHeader>
      <CardContent className="space-y-3">
        <div><p className="font-medium">{detail.label}</p><p className="text-xs text-muted-foreground">Confidence: {detail.confidence}</p></div>
        {detail.evidence && <blockquote className="border-l-2 border-primary pl-3 italic">{detail.evidence}</blockquote>}
        <div><p className="font-medium">{detail.licence_label}</p>{detail.licence_names && <p className="text-muted-foreground">{detail.licence_names}</p>}</div>
        {detail.right_to_work && <div><p className="font-medium">Right to work wording</p><p className="text-muted-foreground">{detail.right_to_work}</p></div>}
        {detail.cautions.length > 0 && <ul className="list-disc space-y-1 pl-4 text-xs text-muted-foreground">{detail.cautions.map((text) => <li key={text}>{text}</li>)}</ul>}
        <p className="text-xs text-muted-foreground">Checked {formatDateTime(detail.checked_at)}. Source: {detail.sources.join('; ')}.</p>
        <Button size="sm" variant="outline" disabled={check.isPending} onClick={() => check.mutate(undefined)}>
          <RefreshCw className={check.isPending ? 'animate-spin' : undefined} /> {check.isPending ? 'Checking' : 'Check again'}
        </Button>
      </CardContent>
    </Card>
  )
}
