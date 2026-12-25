import { ArrowDown, ArrowLeft, ArrowUp, CircleAlert, CircleCheck, Download, Trash2, UserRound } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Pill } from '@/components/badges'
import { Failed, Field, Loading, TagInput } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { api, jobPath, type CVContent, type CVEntry, type DocumentDetail, type LetterContent } from '@/lib/api'
import { useApi, useChange } from '@/lib/hooks'

export function DocumentPage() {
  const { id = '' } = useParams()
  const { data, error, refetch } = useApi<DocumentDetail>(`/documents/${encodeURIComponent(id)}`)
  if (error) return <Failed error={error} retry={refetch} />
  if (!data) return <Loading />
  return (
    <>
      <Button asChild variant="ghost" size="sm"><Link to="/documents"><ArrowLeft /> CV & Documents</Link></Button>
      {data.kind === 'upload' ? <Upload item={data} /> : <Editor key={data.id} item={data} />}
    </>
  )
}

function DeleteButton({ item }: { item: DocumentDetail }) {
  const navigate = useNavigate()
  const [sure, setSure] = useState(false)
  const remove = useChange(() => api(`/documents/${item.id}`, 'DELETE'), { done: 'Deleted', onSuccess: () => navigate('/documents', { replace: true }) })
  return (
    <Button variant={sure ? 'destructive' : 'ghost'} disabled={remove.isPending} onBlur={() => setSure(false)} onClick={() => (sure ? remove.mutate(undefined) : setSure(true))}>
      <Trash2 /> {sure ? 'Delete for good' : 'Delete'}
    </Button>
  )
}

function Upload({ item }: { item: DocumentDetail }) {
  return (
    <>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div><h1 className="text-2xl font-semibold tracking-tight break-words">{item.title}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{item.file_name} · {Math.max(1, Math.round((item.file_size ?? 0) / 1024))} KB · kept exactly as you uploaded it</p></div>
        <div className="flex flex-wrap gap-2">
          {item.text && !item.job_uid && <Button asChild><Link to={`/profile?from=${item.id}`}><UserRound /> Fill my profile from this CV</Link></Button>}
          <Button asChild variant="outline"><a href={`/api/documents/${item.id}/file`} download><Download /> Download</a></Button>
          <DeleteButton item={item} />
        </div>
      </header>
      {item.notes.map((note) => <p key={note} className="rounded-xl border bg-card p-4 text-sm">{note}</p>)}
      {item.text && <Card><CardHeader><CardTitle><h2>Text that was found</h2></CardTitle></CardHeader><CardContent><p className="break-words whitespace-pre-line">{item.text}</p></CardContent></Card>}
    </>
  )
}

function Editor({ item }: { item: DocumentDetail }) {
  const [title, setTitle] = useState(item.title)
  const [content, setContent] = useState(item.content!)
  const changed = title !== item.title || JSON.stringify(content) !== JSON.stringify(item.content)
  const save = useChange(() => api<DocumentDetail>(`/documents/${item.id}`, 'PUT', { title, content: withoutBlankPoints(content) }), { done: 'Draft saved', onSuccess: (saved) => setContent(saved.content!) })
  const approve = useChange((accept_warnings: boolean) => api<DocumentDetail>(`/documents/${item.id}/approve`, 'POST', { accept_warnings }), { done: 'Approved. You can download it now.' })
  const approved = item.status === 'approved'
  return (
    <form className="space-y-6" onSubmit={(event) => { event.preventDefault(); save.mutate(undefined) }}>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold tracking-tight break-words">{item.title}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <Pill tone={approved ? 'good' : 'warn'}>{approved ? 'Approved' : 'Draft'}</Pill>
            {item.job_uid && <Link className="underline hover:text-primary" to={jobPath(item.job_uid)}>{[item.job_title, item.company].filter(Boolean).join(' at ')}</Link>}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {approved && !changed && (['docx', 'pdf'] as const).map((format) => (
            <Button key={format} asChild variant={format === 'docx' ? 'default' : 'outline'}><a href={`/api/documents/${item.id}/export?format=${format}`} download><Download /> {format === 'docx' ? 'Word' : 'PDF'}</a></Button>))}
          <DeleteButton item={item} />
        </div>
      </header>

      {item.notes.length > 0 && <ul className="space-y-1 rounded-xl border bg-card p-4 text-sm text-muted-foreground">{item.notes.map((note) => <li key={note}>{note}</li>)}</ul>}
      {item.warnings.length > 0 && (
        <section role="alert" className="space-y-2 rounded-xl bg-amber-500/15 p-4 text-sm text-amber-900 dark:text-amber-200">
          <h2 className="flex items-center gap-2 font-medium"><CircleAlert className="size-4" aria-hidden />Check these before you approve</h2>
          <ul className="list-disc space-y-1 pl-5">{item.warnings.map((text) => <li key={text}>{text}</li>)}</ul>
        </section>
      )}

      <Card><CardContent><Field label="Name of this document" htmlFor="title" hint="Only for you. It is not printed."><Input id="title" required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} /></Field></CardContent></Card>
      {item.kind === 'cv'
        ? <CVFields content={content as CVContent} onChange={setContent} />
        : <LetterFields content={content as LetterContent} onChange={setContent} />}

      <div className="sticky bottom-0 -mx-1 flex flex-wrap items-center gap-3 border-t bg-background/95 px-1 py-3 backdrop-blur">
        <Button type="submit" variant={changed ? 'default' : 'outline'} disabled={!changed || save.isPending}>Save draft</Button>
        {!approved && (
          <Button type="button" disabled={changed || approve.isPending} onClick={() => approve.mutate(item.warnings.length > 0)}>
            <CircleCheck /> {item.warnings.length ? 'It is all true, approve' : 'Approve'}
          </Button>
        )}
        <span className="text-sm text-muted-foreground">
          {changed ? (approved ? 'Saving makes this a draft again' : 'Save before you approve') : approved ? '' : 'Read every line first. You can download it once it is approved.'}
        </span>
      </div>
    </form>
  )
}

/** The boxes keep empty lines while you type. They are not part of the document. */
function withoutBlankPoints(content: CVContent | LetterContent) {
  if (!('projects' in content)) return content
  const tidy = (items: CVEntry[]) => items.map((item) => ({ ...item, points: item.points.map((point) => point.trim()).filter(Boolean) }))
  return { ...content, projects: tidy(content.projects), employment: tidy(content.employment), education: tidy(content.education) }
}

function CVFields({ content, onChange }: { content: CVContent; onChange: (content: CVContent) => void }) {
  const set = (changes: Partial<CVContent>) => onChange({ ...content, ...changes })
  return (
    <>
      <Card><CardHeader><CardTitle><h2>Top of the page</h2></CardTitle></CardHeader><CardContent className="space-y-5">
        <Contact content={content} set={set} />
        <Field label="Summary" htmlFor="summary"><Textarea id="summary" maxLength={3000} value={content.summary} onChange={(event) => set({ summary: event.target.value })} /></Field>
        <Field label="Skills" htmlFor="skills" hint="What this job asks for comes first."><TagInput id="skills" value={content.skills} onChange={(skills) => set({ skills })} /></Field>
      </CardContent></Card>
      <Entries title="Projects" items={content.projects} onChange={(projects) => set({ projects })} />
      <Entries title="Experience" items={content.employment} onChange={(employment) => set({ employment })} />
      <Entries title="Education" items={content.education} onChange={(education) => set({ education })} />
      <Card><CardHeader><CardTitle><h2>Extras</h2></CardTitle></CardHeader><CardContent className="space-y-5">
        <Lines id="certifications" label="Certifications" value={content.certifications} onChange={(certifications) => set({ certifications })} />
        <Lines id="achievements" label="Achievements" value={content.achievements} onChange={(achievements) => set({ achievements })} />
      </CardContent></Card>
    </>
  )
}

function Contact({ content, set }: { content: CVContent | LetterContent; set: (changes: { name?: string; contact?: string[] }) => void }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Field label="Your name" htmlFor="name"><Input id="name" value={content.name} onChange={(event) => set({ name: event.target.value })} /></Field>
      <Lines id="contact" label="Contact line" hint="One item per line." value={content.contact} onChange={(contact) => set({ contact })} />
    </div>
  )
}

function Lines({ id, label, hint = 'One per line.', value, onChange }: { id: string; label: string; hint?: string; value: string[]; onChange: (value: string[]) => void }) {
  // Keep what is typed, including an empty last line, and pass on only the lines with text.
  const [text, setText] = useState(value.join('\n'))
  return (
    <Field label={label} htmlFor={id} hint={hint}>
      <Textarea id={id} value={text} onChange={(event) => { setText(event.target.value); onChange(event.target.value.split('\n').map((line) => line.trim()).filter(Boolean)) }} />
    </Field>
  )
}

function Entries({ title, items, onChange }: { title: string; items: CVEntry[]; onChange: (items: CVEntry[]) => void }) {
  if (!items.length) return null
  const change = (index: number, changes: Partial<CVEntry>) => onChange(items.map((item, place) => (place === index ? { ...item, ...changes } : item)))
  const move = (index: number, by: number) => {
    const next = [...items]
    ;[next[index], next[index + by]] = [next[index + by], next[index]]
    onChange(next)
  }
  return (
    <Card>
      <CardHeader><CardTitle><h2>{title}</h2></CardTitle><CardAction className="text-xs text-muted-foreground">{items.filter((item) => item.include).length} of {items.length} shown</CardAction></CardHeader>
      <CardContent className="space-y-4">
        {items.map((item, index) => {
          const id = `${title}-${index}`
          return (
            <fieldset key={index} className={`space-y-4 rounded-lg border p-4 ${item.include ? '' : 'opacity-60'}`}>
              <legend className="sr-only">{item.title}</legend>
              <div className="flex items-center gap-1">
                <label className="mr-auto flex items-center gap-2 text-sm"><Switch checked={item.include} onCheckedChange={(include) => change(index, { include })} aria-label={`Show ${item.title}`} /> Show in this CV</label>
                <Button type="button" size="icon-sm" variant="ghost" aria-label={`Move ${item.title} up`} disabled={!index} onClick={() => move(index, -1)}><ArrowUp /></Button>
                <Button type="button" size="icon-sm" variant="ghost" aria-label={`Move ${item.title} down`} disabled={index === items.length - 1} onClick={() => move(index, 1)}><ArrowDown /></Button>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Heading" htmlFor={`${id}-title`}><Input id={`${id}-title`} value={item.title} onChange={(event) => change(index, { title: event.target.value })} /></Field>
                <Field label="Detail" htmlFor={`${id}-sub`}><Input id={`${id}-sub`} value={item.subtitle} onChange={(event) => change(index, { subtitle: event.target.value })} /></Field>
              </div>
              <Field label="Points" htmlFor={`${id}-points`} hint="One per line.">
                <Textarea id={`${id}-points`} value={item.points.join('\n')} onChange={(event) => change(index, { points: event.target.value.split('\n') })} />
              </Field>
            </fieldset>
          )
        })}
      </CardContent>
    </Card>
  )
}

function LetterFields({ content, onChange }: { content: LetterContent; onChange: (content: LetterContent) => void }) {
  const set = (changes: Partial<LetterContent>) => onChange({ ...content, ...changes })
  const text = (name: 'date' | 'employer' | 'greeting' | 'closing', label: string) => (
    <Field label={label} htmlFor={name}><Input id={name} value={content[name]} onChange={(event) => set({ [name]: event.target.value })} /></Field>
  )
  const count = content.body.split(/\s+/).filter(Boolean).length
  return (
    <Card><CardHeader><CardTitle><h2>Letter</h2></CardTitle></CardHeader><CardContent className="space-y-5">
      <Contact content={content} set={set} />
      <div className="grid gap-4 sm:grid-cols-3">{text('date', 'Date')}{text('employer', 'Employer')}{text('greeting', 'Greeting')}</div>
      <Field label="Letter" htmlFor="body" hint={`${count} words. Leave an empty line between paragraphs.`}><Textarea id="body" className="min-h-72" maxLength={10000} value={content.body} onChange={(event) => set({ body: event.target.value })} /></Field>
      {text('closing', 'Closing')}
    </CardContent></Card>
  )
}
