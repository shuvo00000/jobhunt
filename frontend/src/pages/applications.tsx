import { CalendarClock, KanbanSquare, List, Mail, Plus } from 'lucide-react'
import { useState, type DragEvent, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { cn } from 'cn'
import { SponsorshipBadge } from '@/components/badges'
import { MailDialog } from '@/components/mail-dialog'
import { Choice, Empty, Failed, Field, Loading, PageHeader } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { api, applicationPath, STAGES, type Application, type ApplicationDetail, type Stage } from '@/lib/api'
import { capitalise, formatDate } from '@/lib/format'
import { useApi, useChange, useMove } from '@/lib/hooks'

const STAGE_OPTIONS = STAGES.map((stage): [string, string] => [stage, capitalise(stage)])

export function ApplicationsPage() {
  const [view, setView] = useState(() => localStorage.getItem('applications-view') ?? 'board')
  const [text, setText] = useState('')
  const [stage, setStage] = useState('')
  const [sort, setSort] = useState('moved')
  const [adding, setAdding] = useState(false)
  const [reading, setReading] = useState(false)
  const { data, error, refetch } = useApi<Application[]>(`/applications?${new URLSearchParams({ sort })}`, { keep: true })
  const choose = (next: string) => {
    localStorage.setItem('applications-view', next)
    setView(next)
  }
  const needle = text.trim().toLowerCase()
  const items = data?.filter((item) => `${item.title} ${item.company}`.toLowerCase().includes(needle) && (view === 'board' || !stage || item.stage === stage))
  const add = <Button onClick={() => setAdding(true)}><Plus /> Add application</Button>
  return (
    <>
      <PageHeader title="Applications" description="Drag a card to another column, or use its stage menu. Every move is recorded.">
        <div className="flex rounded-lg border p-0.5" role="group" aria-label="View">
          <Button size="sm" variant={view === 'board' ? 'secondary' : 'ghost'} aria-pressed={view === 'board'} onClick={() => choose('board')}><KanbanSquare /> Board</Button>
          <Button size="sm" variant={view === 'list' ? 'secondary' : 'ghost'} aria-pressed={view === 'list'} onClick={() => choose('list')}><List /> List</Button>
        </div>
        {!!data?.length && <Button variant="outline" onClick={() => setReading(true)}><Mail /> Read an email</Button>}
        {add}
      </PageHeader>
      {error ? <Failed error={error} retry={refetch} /> : !data || !items ? <Loading /> : !data.length ? (
        <Empty icon={KanbanSquare} title="No applications yet" action={<div className="flex gap-2">{add}<Button asChild variant="outline"><Link to="/jobs">Discover jobs</Link></Button></div>}>
          Shortlist a job, or add one you found somewhere else.
        </Empty>
      ) : (
        <>
          <div className="flex flex-wrap gap-2">
            <Input className="max-w-xs" aria-label="Filter by title or employer" placeholder="Filter by title or employer" value={text} onChange={(event) => setText(event.target.value)} />
            {view === 'list' && <Choice label="Stage" className="w-40" any="All stages" value={stage} onChange={setStage} options={STAGE_OPTIONS} />}
            <Choice label="Sort by" className="w-44" value={sort} onChange={setSort} options={[['moved', 'Recently moved'], ['deadline', 'Deadline'], ['company', 'Employer']]} />
          </div>
          {view === 'board' ? <Board items={items} /> : <Table items={items} />}
        </>
      )}
      {reading && <MailDialog onClose={() => setReading(false)} />}
      {adding && <AddDialog onClose={() => setAdding(false)} />}
    </>
  )
}

function Board({ items }: { items: Application[] }) {
  const move = useMove()
  const [over, setOver] = useState<Stage | null>(null)
  const drop = (event: DragEvent, stage: Stage) => {
    event.preventDefault()
    setOver(null)
    const uid = event.dataTransfer.getData('text/plain')
    const item = items.find((candidate) => candidate.uid === uid)
    if (item && item.stage !== stage) move(uid, stage)
  }
  return (
    <div className="flex snap-x gap-3 overflow-x-auto pb-4">
      {STAGES.map((stage) => {
        const cards = items.filter((item) => item.stage === stage)
        return (
          <section key={stage} aria-label={capitalise(stage)} onDragOver={(event) => { event.preventDefault(); setOver(stage) }} onDragLeave={() => setOver(null)} onDrop={(event) => drop(event, stage)}
            className={cn('w-64 shrink-0 snap-start rounded-xl border bg-muted/40 p-2 transition-colors', over === stage && 'border-primary bg-accent')}>
            <h2 className="flex justify-between px-2 py-1.5 text-sm font-medium">{capitalise(stage)}<span className="text-muted-foreground">{cards.length}</span></h2>
            <div className="min-h-24 space-y-2">
              {cards.map((item) => (
                <article key={item.uid} draggable onDragStart={(event) => event.dataTransfer.setData('text/plain', item.uid)} className="cursor-grab space-y-2 rounded-lg border bg-card p-3 text-sm active:cursor-grabbing">
                  <Link draggable={false} to={applicationPath(item.uid)} className="block font-medium hover:text-primary hover:underline">{item.title}</Link>
                  <p className="text-muted-foreground">{item.company}</p>
                  <Dates item={item} />
                  <div className="flex flex-wrap gap-1"><SponsorshipBadge sponsorship={item.sponsorship === 'unclear' ? '' : item.sponsorship} licence={item.licence} /></div>
                  <Choice label={`Stage of ${item.title}`} value={item.stage} onChange={(next) => move(item.uid, next as Stage)} options={STAGE_OPTIONS} />
                </article>
              ))}
            </div>
          </section>
        )
      })}
    </div>
  )
}

function Dates({ item }: { item: Application }) {
  const lines = [
    item.stage === 'interview' && item.interview_at && `Interview ${formatDate(item.interview_at)}`,
    item.next_follow_up && `Follow up ${formatDate(item.next_follow_up)}`,
    ['shortlisted', 'preparing', 'assessment'].includes(item.stage) && item.deadline && `Deadline ${formatDate(item.deadline)}`,
    item.applied_on && `Applied ${formatDate(item.applied_on)}`,
  ].filter(Boolean)
  if (!lines.length) return null
  return <ul className="space-y-0.5 text-xs text-muted-foreground">{lines.map((line) => <li key={String(line)} className="flex items-center gap-1.5"><CalendarClock className="size-3" aria-hidden />{line}</li>)}</ul>
}

function Table({ items }: { items: Application[] }) {
  const move = useMove()
  if (!items.length) return <Empty icon={List} title="No applications match" />
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <table className="w-full min-w-2xl text-left text-sm">
        <thead className="border-b text-muted-foreground"><tr>{['Role', 'Stage', 'Applied', 'Deadline', 'Follow-up'].map((name) => <th key={name} className="px-4 py-2.5 font-medium">{name}</th>)}</tr></thead>
        <tbody className="divide-y">
          {items.map((item) => (
            <tr key={item.uid}>
              <td className="px-4 py-2.5"><Link to={applicationPath(item.uid)} className="font-medium hover:text-primary hover:underline">{item.title}</Link><p className="text-muted-foreground">{item.company}</p></td>
              <td className="px-4 py-2.5"><Choice label={`Stage of ${item.title}`} className="w-36" value={item.stage} onChange={(next) => move(item.uid, next as Stage)} options={STAGE_OPTIONS} /></td>
              {[item.applied_on, item.deadline, item.next_follow_up].map((date, index) => <td key={index} className="px-4 py-2.5 whitespace-nowrap">{formatDate(date) || '–'}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function AddDialog({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate()
  const [job, setJob] = useState({ title: '', company: '', location: '', url: '', description: '' })
  const [stage, setStage] = useState('shortlisted')
  const create = useChange(() => api<ApplicationDetail>('/applications', 'POST', { job, stage }), {
    done: 'Application added', onSuccess: (created) => navigate(applicationPath(created.uid)),
  })
  const input = (name: 'title' | 'company' | 'location' | 'url', label: string, required = false, placeholder = '') => (
    <Field label={label} htmlFor={name}>
      <Input id={name} type={name === 'url' ? 'url' : 'text'} required={required} maxLength={200} placeholder={placeholder} value={job[name]} onChange={(event) => setJob({ ...job, [name]: event.target.value })} />
    </Field>
  )
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90svh] overflow-y-auto sm:max-w-lg">
        <DialogHeader><DialogTitle>Add application</DialogTitle><DialogDescription>For a job you found outside JobHunt.</DialogDescription></DialogHeader>
        <form className="space-y-4" onSubmit={(event: FormEvent) => { event.preventDefault(); create.mutate(undefined) }}>
          {input('title', 'Job title', true)}{input('company', 'Employer', true)}
          <div className="grid gap-4 sm:grid-cols-2">{input('location', 'Location')}
            <Field label="Stage"><Choice label="Stage" value={stage} onChange={setStage} options={STAGE_OPTIONS} /></Field></div>
          {input('url', 'Link to the advert', false, 'https://')}
          <Field label="Advert text" htmlFor="description" hint="Paste it to get the sponsorship and suitability checks, and to keep a copy.">
            <Textarea id="description" rows={6} maxLength={50000} className="max-h-60" value={job.description} onChange={(event) => setJob({ ...job, description: event.target.value })} />
          </Field>
          <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" disabled={create.isPending}>Add application</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  )
}
