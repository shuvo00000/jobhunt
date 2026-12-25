import { LoaderCircle, Pencil, Plus, Search as SearchIcon, SlidersHorizontal } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { Choice, Empty, Failed, PageHeader } from '@/components/common'
import { JobResults } from '@/components/job-results'
import { RunStatus } from '@/components/run-status'
import { SearchDialog } from '@/components/search-dialog'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { api, type Run, type Search } from '@/lib/api'
import { SOURCE_NAMES, sourceName } from '@/lib/format'
import { useApi, useChange, useLatestRun } from '@/lib/hooks'

const FILTERS = ['view', 'q', 'company', 'location', 'skill', 'source', 'level', 'work_mode', 'sponsorship', 'licensed', 'salary_min', 'days', 'sort']

export function DiscoverPage() {
  const [params, setParams] = useSearchParams()
  const filters = Object.fromEntries(FILTERS.flatMap((name) => (params.get(name) ? [[name, params.get(name)!]] : [])))
  const set = (changes: Record<string, string>) => setParams((current) => {
    const next = new URLSearchParams(current)
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value)
      else next.delete(name)
    }
    next.delete('page')
    return next
  }, { replace: true })
  const filtered = Object.keys(filters).some((name) => name !== 'sort')
  return (
    <>
      <PageHeader title="Discover Jobs" description="Run a saved search to fetch new adverts from the job boards, then filter what has been found." />
      <SearchRunner />
      <Filters filters={filters} set={set} clear={() => setParams({}, { replace: true })} />
      <JobResults filters={filters} empty={
        <Empty icon={SearchIcon} title={filtered ? 'No jobs match these filters' : 'No new jobs yet'}
          action={filtered && <Button variant="outline" onClick={() => setParams({}, { replace: true })}>Clear filters</Button>}>
          {filtered ? 'Try removing one. The filters only look at jobs already found.' : 'Run a search above. Jobs you shortlist move to Applications.'}
        </Empty>} />
    </>
  )
}

function SearchRunner() {
  const client = useQueryClient()
  const { data: searches, error, refetch } = useApi<Search[]>('/searches')
  const [chosen, setChosen] = useState<number>()
  const [editing, setEditing] = useState<Search | 'new' | null>(null)
  const run = useLatestRun()
  const start = useChange((id: number) => api<Run>('/jobs/search', 'POST', { search_id: id }), {
    onSuccess: (started) => client.setQueryData(['latest-run'], started),
  })
  if (error) return <Failed error={error} retry={refetch} />
  if (!searches) return null
  const search = searches.find((item) => item.id === chosen) ?? searches[0]
  const running = run?.status === 'running' || start.isPending
  return (
    <Card>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <Choice label="Saved search" className="w-56" value={String(search.id)} onChange={(id) => setChosen(Number(id))}
            options={searches.map((item) => [String(item.id), item.name])} />
          <Button disabled={running || !search.usable_sources.length} onClick={() => start.mutate(search.id)}>
            {running ? <LoaderCircle className="animate-spin" /> : <SearchIcon />} {running ? 'Searching' : 'Search job boards'}
          </Button>
          <Button variant="outline" onClick={() => setEditing(search)}><Pencil /> Edit</Button>
          <Button variant="ghost" onClick={() => setEditing('new')}><Plus /> New search</Button>
        </div>
        {search.usable_sources.length
          ? <p className="text-sm text-muted-foreground">{describe(search)}</p>
          : <p className="text-sm text-amber-800 dark:text-amber-300">
              This search has nowhere to look yet. Edit it to add a company board, which needs no key, or put Adzuna or Reed keys in the .env file.
            </p>}
        {run && <RunStatus run={run} />}
      </CardContent>
      {editing && <SearchDialog key={editing === 'new' ? 'new' : editing.id} search={editing === 'new' ? { ...search, name: '' } : editing} isNew={editing === 'new'}
        canDelete={searches.length > 1} onClose={() => setEditing(null)} onSaved={(saved) => setChosen(saved.id)} />}
    </Card>
  )
}

function describe(search: Search) {
  const boards = [...search.greenhouse_boards, ...search.lever_sites]
  const keyword = search.usable_sources.some((name) => name === 'adzuna' || name === 'reed')
  return [
    `Uses ${search.usable_sources.map(sourceName).join(', ')}`,
    keyword && `${search.terms.join(', ')} within ${search.distance} miles of ${search.location}`,
    boards.length > 0 && `company boards: ${boards.join(', ')}`,
  ].filter(Boolean).join(' · ')
}

const SORTS: [string, string][] = [['newest', 'Newest first'], ['match', 'Best match'], ['salary', 'Highest salary'], ['closing', 'Closing soonest']]

function Filters({ filters, set, clear }: { filters: Record<string, string>; set: (changes: Record<string, string>) => void; clear: () => void }) {
  const [open, setOpen] = useState(false)
  const active = Object.keys(filters).filter((name) => !['sort', 'q', 'view'].includes(name)).length
  const choice = (name: string, any: string, options: [string, string][]) => (
    <Choice label={any} any={any} value={filters[name] ?? ''} onChange={(value) => set({ [name]: value })} options={options} />
  )
  return (
    <section aria-label="Filters" className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <div className="min-w-52 grow"><TextFilter label="Search title, employer and advert" value={filters.q ?? ''} onChange={(q) => set({ q })} /></div>
        <Choice label="Which jobs" className="w-40" value={filters.view ?? 'open'} onChange={(view) => set({ view: view === 'open' ? '' : view })}
          options={[['open', 'To review'], ['hidden', 'Hidden'], ['all', 'All jobs']]} />
        <Choice label="Sort by" className="w-40" value={filters.sort ?? 'newest'} onChange={(sort) => set({ sort: sort === 'newest' ? '' : sort })} options={SORTS} />
        <Button variant="outline" aria-expanded={open} onClick={() => setOpen(!open)}><SlidersHorizontal /> Filters{active > 0 && ` (${active})`}</Button>
        {(active > 0 || filters.q) && <Button variant="ghost" onClick={clear}>Clear</Button>}
      </div>
      {open && (
        <div className="grid gap-2 rounded-xl border bg-card p-4 sm:grid-cols-2 lg:grid-cols-4">
          <TextFilter label="Employer" value={filters.company ?? ''} onChange={(company) => set({ company })} />
          <TextFilter label="Location" value={filters.location ?? ''} onChange={(location) => set({ location })} />
          <TextFilter label="Skill, such as Python" value={filters.skill ?? ''} onChange={(skill) => set({ skill })} />
          <TextFilter label="Salary of at least (£)" type="number" value={filters.salary_min ?? ''} onChange={(value) => set({ salary_min: Number(value) > 0 ? String(Math.round(Number(value))) : '' })} />
          {choice('level', 'Any level', [['graduate', 'Graduate'], ['junior', 'Junior'], ['entry', 'Entry level'], ['graduate,junior,entry', 'Any early career'], ['internship', 'Internship'], ['senior', 'Senior']])}
          {choice('work_mode', 'Any work mode', [['remote', 'Remote'], ['hybrid', 'Hybrid'], ['onsite', 'On site']])}
          {choice('sponsorship', 'Any sponsorship wording', [['offers', 'Offered'], ['offers,unclear', 'Offered or not mentioned'], ['unclear', 'Not mentioned'], ['doubtful', 'Doubtful wording'], ['refuses', 'Refused']])}
          {choice('licensed', 'Any employer', [['true', 'On the sponsor register']])}
          {choice('days', 'Posted any time', [['1', 'Last day'], ['3', 'Last 3 days'], ['7', 'Last week'], ['30', 'Last month']])}
          {choice('source', 'Any source', Object.entries(SOURCE_NAMES))}
        </div>
      )}
    </section>
  )
}

/** Waits for a pause in typing before it searches. */
function TextFilter({ label, value, onChange, type = 'text' }: { label: string; value: string; onChange: (value: string) => void; type?: string }) {
  const [text, setText] = useState(value)
  useEffect(() => setText(value), [value])
  useEffect(() => {
    if (text === value) return
    const timer = setTimeout(() => onChange(text.trim()), 350)
    return () => clearTimeout(timer)
  }, [text]) // eslint-disable-line react-hooks/exhaustive-deps
  return <Input type={type} min={type === 'number' ? 0 : undefined} aria-label={label} placeholder={label} value={text} onChange={(event) => setText(event.target.value)} />
}
