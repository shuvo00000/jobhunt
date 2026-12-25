import { FileText, Plus, Trash2 } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Choice, Failed, Field, Loading, PageHeader, TagInput } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { api, type Education, type EducationLevel, type Employment, type Profile, type Project } from '@/lib/api'
import { useApi, useChange } from '@/lib/hooks'

const EDUCATION_LEVELS: [EducationLevel, string][] = [
  ['school', 'School or college'], ['foundation', 'HNC, HND or foundation'], ['bachelor', "Bachelor's degree"], ['master', "Master's degree"], ['doctorate', 'Doctorate'], ['other', 'Other'],
]

export function ProfilePage() {
  const [params, setParams] = useSearchParams()
  const from = params.get('from')
  const { data, error, refetch } = useApi<Profile>('/profile')
  const cv = useApi<Profile>(`/documents/${encodeURIComponent(from ?? '')}/profile`, { enabled: !!from })
  if (error ?? cv.error) return <Failed error={(error ?? cv.error)!} retry={() => void (error ? refetch() : cv.refetch())} />
  if (!data || (from && !cv.data)) return <Loading />
  const start = from && cv.data ? addFromCV(data, cv.data) : data
  return (
    <>
      <PageHeader title="My Profile" description="Jobs are scored against this, on this computer. Write only what you could back up in an interview: overstating it gives you worse recommendations." />
      {from && (
        <div role="status" className="flex flex-wrap items-center gap-3 rounded-xl border border-primary/50 bg-card p-4 text-sm">
          <FileText className="size-4 shrink-0 text-primary" aria-hidden />
          <p className="grow">Filled in from your CV. What you had already is unchanged. Layouts vary, so check each part, then press Save profile. Nothing is saved until you do.</p>
          <Button size="sm" variant="outline" onClick={() => setParams({}, { replace: true })}>Undo</Button>
        </div>
      )}
      <ProfileForm key={from ?? 'saved'} initial={start} unsaved={!!from} onSaved={() => setParams({}, { replace: true })} />
    </>
  )
}

/** Add what a CV says without replacing anything that is already in the profile. */
export function addFromCV(profile: Profile, cv: Profile): Profile {
  const same = (text: string) => text.trim().toLowerCase()
  const merge = <Item,>(mine: Item[], found: Item[], key: (item: Item) => string) => [...mine, ...found.filter((item) => !mine.some((other) => same(key(other)) === same(key(item))))]
  const text = (name: 'name' | 'email' | 'phone' | 'website' | 'summary') => profile[name] || cv[name]
  return {
    ...profile, name: text('name'), email: text('email'), phone: text('phone'), website: text('website'), summary: text('summary'),
    skills: merge(profile.skills, cv.skills, String), certifications: merge(profile.certifications, cv.certifications, String), achievements: merge(profile.achievements, cv.achievements, String),
    projects: merge(profile.projects, cv.projects, (item) => item.name),
    employment: merge(profile.employment, cv.employment, (item) => `${item.title} ${item.employer}`),
    education: merge(profile.education, cv.education, (item) => `${item.level} ${item.subject} ${item.institution}`),
  }
}

function ProfileForm({ initial, unsaved, onSaved }: { initial: Profile; unsaved: boolean; onSaved: () => void }) {
  const [form, setForm] = useState(initial)
  const [changed, setChanged] = useState(unsaved)
  const set = (changes: Partial<Profile>) => {
    setForm((current) => ({ ...current, ...changes }))
    setChanged(true)
  }
  const save = useChange((body: Profile) => api<Profile>('/profile', 'PUT', body), {
    done: 'Profile saved. Match scores are up to date.', onSuccess: (saved) => { setForm(saved); setChanged(false); onSaved() },
  })
  useEffect(() => {
    if (!changed) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [changed])
  const text = (name: 'name' | 'email' | 'phone' | 'website' | 'work_authorisation', label: string, type = 'text', placeholder = '') => (
    <Field label={label} htmlFor={name}><Input id={name} type={type} maxLength={200} placeholder={placeholder} value={form[name]} onChange={(event) => set({ [name]: event.target.value })} /></Field>
  )
  const number = (name: 'years_experience' | 'salary_min', label: string, max: number, hint: string) => (
    <Field label={label} htmlFor={name} hint={hint}><Input id={name} type="number" min={0} max={max} value={form[name] ?? ''} onChange={(event) => set({ [name]: event.target.value === '' ? null : event.target.valueAsNumber })} /></Field>
  )
  return (
    <form className="space-y-6" onSubmit={(event) => { event.preventDefault(); save.mutate(form) }}>
      <Section title="Skills and goals">
        <Field label="Skills" htmlFor="skills" hint="Separate with commas or Enter. Skills found in your projects, jobs and studies below count too.">
          <TagInput id="skills" value={form.skills} onChange={(skills) => set({ skills })} placeholder="Python, SQL, Git" />
        </Field>
        <Field label="Target job titles" htmlFor="titles"><TagInput id="titles" value={form.target_titles} onChange={(target_titles) => set({ target_titles })} placeholder="Graduate software engineer" /></Field>
        <Field label="Preferred locations" htmlFor="places"><TagInput id="places" value={form.locations} onChange={(locations) => set({ locations })} placeholder="London, Manchester" /></Field>
        <div className="grid gap-4 sm:grid-cols-2">
          {number('years_experience', 'Years of commercial experience', 60, 'Use 0 if you are a new graduate. Leave empty to skip this.')}
          {number('salary_min', 'Lowest salary you would accept (£)', 1_000_000, 'Kept for later. It does not affect the score yet.')}
        </div>
        <label className="flex max-w-md items-center justify-between gap-4 text-sm">
          <span>I need visa sponsorship<span className="block text-xs text-muted-foreground">Adds sponsorship to the score, and caps jobs that refuse it.</span></span>
          <Switch aria-label="I need visa sponsorship" checked={form.needs_sponsorship} onCheckedChange={(needs_sponsorship) => set({ needs_sponsorship })} />
        </label>
      </Section>

      <Entries<Project> title="Projects" singular="project" items={form.projects} onChange={(projects) => set({ projects })} blank={{ name: '', description: '', skills: [], url: '' }}
        label={(item) => item.name} render={(item, change, id) => (
          <>
            <div className="grid gap-4 sm:grid-cols-2">
              <Text id={`${id}-name`} label="Name" required value={item.name} onChange={(name) => change({ name })} />
              <Text id={`${id}-url`} label="Link" type="url" placeholder="https://" value={item.url} onChange={(url) => change({ url })} />
            </div>
            <Long id={`${id}-text`} label="What you built, and your part in it" value={item.description} onChange={(description) => change({ description })} />
            <Field label="Skills used" htmlFor={`${id}-skills`}><TagInput id={`${id}-skills`} value={item.skills} onChange={(skills) => change({ skills })} /></Field>
          </>)} />

      <Entries<Education> title="Education" singular="education" items={form.education} onChange={(education) => set({ education })} blank={{ institution: '', level: 'bachelor', subject: '', grade: '', end_year: null, details: '' }}
        label={(item) => item.subject || item.institution} render={(item, change, id) => (
          <>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Level"><Choice label="Level" value={item.level} onChange={(level) => change({ level: level as EducationLevel })} options={EDUCATION_LEVELS} /></Field>
              <Text id={`${id}-subject`} label="Subject" value={item.subject} onChange={(subject) => change({ subject })} />
              <Text id={`${id}-institution`} label="University or school" value={item.institution} onChange={(institution) => change({ institution })} />
              <div className="grid grid-cols-2 gap-4">
                <Text id={`${id}-grade`} label="Grade" placeholder="2:1" value={item.grade} onChange={(grade) => change({ grade })} />
                <Field label="Finish year" htmlFor={`${id}-year`}><Input id={`${id}-year`} type="number" min={1950} max={2100} value={item.end_year ?? ''} onChange={(event) => change({ end_year: event.target.value === '' ? null : event.target.valueAsNumber })} /></Field>
              </div>
            </div>
            <Long id={`${id}-text`} label="Relevant modules or dissertation" value={item.details} onChange={(details) => change({ details })} />
          </>)} />

      <Entries<Employment> title="Work experience" singular="job" items={form.employment} onChange={(employment) => set({ employment })} blank={{ employer: '', title: '', dates: '', description: '', skills: [] }}
        label={(item) => item.title} render={(item, change, id) => (
          <>
            <div className="grid gap-4 sm:grid-cols-3">
              <Text id={`${id}-title`} label="Job title" required value={item.title} onChange={(title) => change({ title })} />
              <Text id={`${id}-employer`} label="Employer" required value={item.employer} onChange={(employer) => change({ employer })} />
              <Text id={`${id}-dates`} label="Dates" placeholder="Jun 2025 to Sep 2025" value={item.dates} onChange={(dates) => change({ dates })} />
            </div>
            <Long id={`${id}-text`} label="What you did" value={item.description} onChange={(description) => change({ description })} />
            <Field label="Skills used" htmlFor={`${id}-skills`}><TagInput id={`${id}-skills`} value={item.skills} onChange={(skills) => change({ skills })} /></Field>
          </>)} />

      <Section title="About you">
        <Long id="summary" label="Summary" value={form.summary} onChange={(summary) => set({ summary })} />
        <Field label="Certifications" htmlFor="certifications"><TagInput id="certifications" value={form.certifications} onChange={(certifications) => set({ certifications })} /></Field>
        <Field label="Achievements" htmlFor="achievements" hint="Press Enter after each one."><TagInput id="achievements" value={form.achievements} onChange={(achievements) => set({ achievements })} /></Field>
        <div className="grid gap-4 sm:grid-cols-2">
          {text('name', 'Name')}{text('email', 'Email', 'email')}{text('phone', 'Phone', 'tel')}{text('website', 'Website', 'url', 'https://')}
          {text('work_authorisation', 'Work authorisation', 'text', 'For example: Graduate visa until 2028')}
        </div>
        <p className="text-xs text-muted-foreground">Your name, contact details and work authorisation are kept for your CV and letters. They are never sent to an AI model.</p>
      </Section>

      <div className="sticky bottom-0 -mx-1 flex items-center gap-3 border-t bg-background/95 px-1 py-3 backdrop-blur">
        <Button type="submit" disabled={save.isPending}>Save profile</Button>
        {changed && <span className="text-sm text-muted-foreground">You have unsaved changes</span>}
      </div>
    </form>
  )
}

function Section({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return <Card><CardHeader><CardTitle><h2>{title}</h2></CardTitle>{action && <CardAction>{action}</CardAction>}</CardHeader><CardContent className="space-y-5">{children}</CardContent></Card>
}

function Entries<Item>({ title, singular, items, onChange, blank, label, render }: {
  title: string; singular: string; items: Item[]; onChange: (items: Item[]) => void; blank: Item; label: (item: Item) => string
  render: (item: Item, change: (changes: Partial<Item>) => void, id: string) => ReactNode
}) {
  return (
    <Section title={title} action={<Button type="button" size="sm" variant="outline" onClick={() => onChange([...items, blank])}><Plus /> Add {singular}</Button>}>
      {!items.length && <p className="text-sm text-muted-foreground">Nothing added yet.</p>}
      {items.map((item, index) => (
        <fieldset key={index} className="space-y-4 rounded-lg border p-4">
          <legend className="sr-only">{label(item) || `New ${singular}`}</legend>
          {render(item, (changes) => onChange(items.map((other, place) => (place === index ? { ...other, ...changes } : other))), `${singular}-${index}`)}
          <Button type="button" size="sm" variant="ghost" aria-label={`Remove ${label(item) || singular}`} onClick={() => onChange(items.filter((_, place) => place !== index))}><Trash2 /> Remove</Button>
        </fieldset>
      ))}
    </Section>
  )
}

function Text({ id, label, value, onChange, ...rest }: { id: string; label: string; value: string; onChange: (value: string) => void; required?: boolean; type?: string; placeholder?: string }) {
  return <Field label={label} htmlFor={id}><Input id={id} maxLength={200} value={value} onChange={(event) => onChange(event.target.value)} {...rest} /></Field>
}

function Long({ id, label, value, onChange }: { id: string; label: string; value: string; onChange: (value: string) => void }) {
  return <Field label={label} htmlFor={id}><Textarea id={id} maxLength={5000} value={value} onChange={(event) => onChange(event.target.value)} /></Field>
}
