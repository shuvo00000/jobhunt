import { ArrowLeft, ExternalLink } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { MatchBadge, SponsorshipBadge } from '@/components/badges'
import { JobDocuments } from '@/components/documents'
import { Choice, Failed, Field, Loading } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { api, applicationPath, jobPath, STAGES, type ApplicationDetail } from '@/lib/api'
import { capitalise, formatDate, formatDateTime } from '@/lib/format'
import { useApi, useChange } from '@/lib/hooks'

export function ApplicationPage() {
  const { uid = '' } = useParams()
  const { data, error, refetch } = useApi<ApplicationDetail>(applicationPath(uid))
  if (error) return <Failed error={error} retry={refetch} />
  if (!data) return <Loading />
  return <Details key={data.uid} item={data} />
}

function Details({ item }: { item: ApplicationDetail }) {
  const navigate = useNavigate()
  const path = applicationPath(item.uid)
  const move = useChange((stage: string) => api<ApplicationDetail | null>(path, 'PATCH', { stage }), {
    done: 'Stage updated', onSuccess: (result) => { if (!result) navigate(jobPath(item.uid), { replace: true }) },
  })
  return (
    <>
      <Button asChild variant="ghost" size="sm"><Link to="/applications"><ArrowLeft /> Applications</Link></Button>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{item.title}</h1>
          <p className="mt-1 text-muted-foreground">{[item.company, item.location, item.salary].filter(Boolean).join(' · ')}</p>
          <div className="mt-3 flex flex-wrap gap-1.5"><MatchBadge match={item.match} /><SponsorshipBadge sponsorship={item.sponsorship} licence={item.licence} /></div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Choice label="Stage" className="w-52" value={item.stage} onChange={(stage) => move.mutate(stage)}
            options={[...STAGES.map((stage): [string, string] => [stage, capitalise(stage)]), ['discovered', 'Remove from applications']]} />
          <Button asChild variant="outline"><Link to={jobPath(item.uid)}>Job analysis</Link></Button>
          <Button asChild variant="outline"><Link to={`/interviews?job=${encodeURIComponent(item.uid)}`}>Practise interview</Link></Button>
          {item.url && <Button asChild variant="outline"><a href={item.url} target="_blank" rel="noreferrer noopener">Open advert <ExternalLink /></a></Button>}
        </div>
      </header>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <div className="space-y-6"><DetailsForm item={item} /><JobDocuments uid={item.uid} canWrite={!!item.match} attach /><FollowUps item={item} /></div>
        <div className="space-y-6"><Notes item={item} />
          <Card>
            <CardHeader><CardTitle><h2>Timeline</h2></CardTitle></CardHeader>
            <CardContent>
              <ol className="space-y-3 border-l pl-4">
                {item.timeline.map((entry, index) => (
                  <li key={index} className="relative before:absolute before:top-1.5 before:-left-[1.3rem] before:size-2 before:rounded-full before:bg-primary">
                    <p>{entry.kind === 'stage' ? <>Stage: <span className="font-medium">{capitalise(entry.text === 'new' ? 'discovered' : entry.text)}</span></> : entry.text}</p>
                    <p className="text-xs text-muted-foreground">{formatDateTime(entry.at)}</p>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
        </div>
      </div>
      {item.description && (
        <details className="rounded-xl border bg-card p-4 text-sm">
          <summary className="cursor-pointer font-medium">Saved copy of the advert</summary>
          <p className="mt-3 leading-relaxed break-words whitespace-pre-line">{item.description}</p>
        </details>
      )}
    </>
  )
}

const DETAILS = ['applied_on', 'deadline', 'interview_at', 'contact_name', 'contact_email'] as const
type DetailName = (typeof DETAILS)[number]

function DetailsForm({ item }: { item: ApplicationDetail }) {
  const [edits, setEdits] = useState<Partial<Record<DetailName, string>>>({})
  const save = useChange((body: object) => api(applicationPath(item.uid), 'PATCH', body), { done: 'Details saved', onSuccess: () => setEdits({}) })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate(Object.fromEntries(Object.entries(edits).map(([name, value]) => [name, value || null])))
  }
  const input = (name: DetailName, label: string, type: string) => (
    <Field label={label} htmlFor={name}>
      <Input id={name} type={type} maxLength={200} value={edits[name] ?? item[name] ?? ''} onChange={(event) => setEdits({ ...edits, [name]: event.target.value })} />
    </Field>
  )
  return (
    <Card>
      <CardHeader><CardTitle><h2>Details</h2></CardTitle></CardHeader>
      <CardContent>
        <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
          {input('applied_on', 'Applied on', 'date')}{input('deadline', 'Deadline', 'date')}
          {input('interview_at', 'Interview', 'datetime-local')}{input('contact_name', 'Contact name', 'text')}
          {input('contact_email', 'Contact email', 'email')}
          <div className="self-end"><Button type="submit" disabled={!Object.keys(edits).length || save.isPending}>Save details</Button></div>
        </form>
      </CardContent>
    </Card>
  )
}

function FollowUps({ item }: { item: ApplicationDetail }) {
  const [due, setDue] = useState('')
  const [note, setNote] = useState('')
  const add = useChange(() => api(`${applicationPath(item.uid)}/follow-ups`, 'POST', { due_on: due, note }), { done: 'Follow-up added', onSuccess: () => { setDue(''); setNote('') } })
  const finish = useChange((input: { id: number; done: boolean }) => api(`/follow-ups/${input.id}`, 'PATCH', { done: input.done }))
  return (
    <Card>
      <CardHeader><CardTitle><h2>Follow-ups</h2></CardTitle></CardHeader>
      <CardContent className="space-y-4">
        {item.follow_ups.length > 0 && (
          <ul className="space-y-2">
            {item.follow_ups.map((entry) => (
              <li key={entry.id}>
                <label className="flex gap-3">
                  <input type="checkbox" className="mt-0.5 size-4 accent-primary" checked={!!entry.done_at} disabled={finish.isPending} onChange={(event) => finish.mutate({ id: entry.id, done: event.target.checked })} />
                  <span className={entry.done_at ? 'text-muted-foreground line-through' : undefined}>{entry.note}<span className="block text-xs text-muted-foreground">{formatDate(entry.due_on)}</span></span>
                </label>
              </li>
            ))}
          </ul>
        )}
        <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => { event.preventDefault(); add.mutate(undefined) }}>
          <Field label="Date" htmlFor="due"><Input id="due" type="date" required value={due} onChange={(event) => setDue(event.target.value)} /></Field>
          <Field label="What to do" htmlFor="what" className="min-w-40 grow"><Input id="what" required maxLength={200} placeholder="Email the recruiter" value={note} onChange={(event) => setNote(event.target.value)} /></Field>
          <Button type="submit" variant="secondary" disabled={add.isPending}>Add</Button>
        </form>
      </CardContent>
    </Card>
  )
}

function Notes({ item }: { item: ApplicationDetail }) {
  const [text, setText] = useState('')
  const add = useChange(() => api(`${applicationPath(item.uid)}/notes`, 'POST', { text }), { done: 'Note added', onSuccess: () => setText('') })
  return (
    <Card>
      <CardHeader><CardTitle><h2>Notes</h2></CardTitle></CardHeader>
      <CardContent className="space-y-3">
        {item.notes && <p className="break-words whitespace-pre-line">{item.notes}</p>}
        <form className="space-y-2" onSubmit={(event) => { event.preventDefault(); add.mutate(undefined) }}>
          <Textarea aria-label="New note" placeholder="Write a note" required maxLength={5000} value={text} onChange={(event) => setText(event.target.value)} />
          <Button type="submit" size="sm" variant="secondary" disabled={!text.trim() || add.isPending}>Add note</Button>
        </form>
      </CardContent>
    </Card>
  )
}
