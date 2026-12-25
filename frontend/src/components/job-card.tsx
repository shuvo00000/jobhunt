import { Bookmark, BookmarkCheck, EyeOff, ListPlus, MapPin, Undo2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { MatchBadge, Pill, SponsorshipBadge, StageBadge } from '@/components/badges'
import { Button } from '@/components/ui/button'
import { applicationPath, jobPath, STAGES, type Job, type Stage } from '@/lib/api'
import { capitalise, formatDate, sourceName } from '@/lib/format'
import { useHide, useSave, useTrack } from '@/lib/hooks'

export function JobCard({ job }: { job: Job }) {
  const facts = [job.salary, job.posted ? `Posted ${formatDate(job.posted)}` : `Found ${formatDate(job.first_seen)}`,
    job.closes && `Closes ${formatDate(job.closes)}`, sourceName(job.source)].filter(Boolean)
  return (
    <article className="rounded-xl border bg-card p-4 transition-colors hover:border-primary/50">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-medium"><Link to={jobPath(job.uid)} className="hover:text-primary hover:underline">{job.title}</Link></h3>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-sm text-muted-foreground">
            <span>{job.company || 'Unnamed employer'}</span>
            {job.location && <span className="flex items-center gap-1"><MapPin className="size-3.5" aria-hidden />{job.location}</span>}
          </p>
        </div>
        <JobActions job={job} />
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5">
        <MatchBadge match={job.match} />
        <SponsorshipBadge sponsorship={job.sponsorship} licence={job.licence} />
        {job.level && <Pill>{capitalise(job.level)}</Pill>}
        {job.work_mode && <Pill>{capitalise(job.work_mode)}</Pill>}
      </div>
      {job.match?.why && <p className="mt-3 text-sm">{job.match.why}</p>}
      {job.hidden_reason && <p className="mt-3 text-sm text-muted-foreground">Hidden: {job.hidden_reason}</p>}
      <p className="mt-3 text-xs text-muted-foreground">{facts.join(' · ')}</p>
    </article>
  )
}

export function JobActions({ job }: { job: Pick<Job, 'uid' | 'status' | 'saved' | 'title'> }) {
  const save = useSave(), hide = useHide(), track = useTrack()
  const hidden = job.status === 'filtered' || job.status === 'archived'
  const tracked = STAGES.includes(job.status as Stage)
  return (
    <div className="flex items-center gap-1">
      {tracked
        ? <Link to={applicationPath(job.uid)}><StageBadge stage={job.status as Stage} /><span className="sr-only">, open the application for {job.title}</span></Link>
        : <Button size="sm" variant="secondary" disabled={track.isPending} onClick={() => track.mutate({ uid: job.uid, stage: 'shortlisted' })}>
            <ListPlus /> Shortlist
          </Button>}
      <Button size="icon-sm" variant="ghost" disabled={save.isPending} aria-pressed={job.saved} title={job.saved ? 'Remove from saved' : 'Save'}
        aria-label={job.saved ? `Remove ${job.title} from saved` : `Save ${job.title}`} onClick={() => save.mutate(job)}>
        {job.saved ? <BookmarkCheck className="text-primary" /> : <Bookmark />}
      </Button>
      {!tracked && (
        <Button size="icon-sm" variant="ghost" disabled={hide.isPending} title={hidden ? 'Bring back' : 'Hide'}
          aria-label={`${hidden ? 'Bring back' : 'Hide'} ${job.title}`} onClick={() => hide.mutate({ uid: job.uid, hidden: !hidden })}>
          {hidden ? <Undo2 /> : <EyeOff />}
        </Button>
      )}
    </div>
  )
}
