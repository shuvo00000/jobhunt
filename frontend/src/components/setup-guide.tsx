import { Check, Circle, X } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { UploadButton } from '@/components/documents'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { api, type CompanyBoard, type Run, type Search, type Setup } from '@/lib/api'
import { useApi, useChange, useLatestRun } from '@/lib/hooks'
import { useState } from 'react'
import { CompanyPicker, withCompany } from '@/components/company-picker'
import { RunStatus } from '@/components/run-status'

/** The steps from an empty installation to the first useful results. It ticks itself off. */
export function SetupGuide() {
  const { data } = useApi<Setup>('/setup')
  const hide = useChange(() => api('/setup', 'PUT', { hidden: true }))
  if (!data || data.hidden || data.steps.every((step) => step.done)) return null
  const next = data.steps.find((step) => !step.done)
  const done = data.steps.filter((step) => step.done).length
  return (
    <Card>
      <CardHeader>
        <CardTitle><h2>{data.finished ? 'Get more out of JobHunt' : 'Set up JobHunt'}</h2></CardTitle>
        <CardAction className="flex items-center gap-2 text-sm text-muted-foreground">{done} of {data.steps.length} done
          {data.finished && <Button size="icon-sm" variant="ghost" aria-label="Hide this guide" disabled={hide.isPending} onClick={() => hide.mutate(undefined)}><X /></Button>}</CardAction>
      </CardHeader>
      <CardContent>
        <ol className="divide-y">
          {data.steps.map((step) => (
            <li key={step.key} className="flex gap-3 py-3 text-sm first:pt-0 last:pb-0">
              {step.done ? <Check className="mt-0.5 size-4 shrink-0 text-emerald-600 dark:text-emerald-400" aria-label="Done" /> : <Circle className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-label="Not done yet" />}
              <div className="min-w-0 grow space-y-2">
                <div><p className={step.done ? 'text-muted-foreground' : 'font-medium'}>{step.title}{step.optional && <span className="font-normal text-muted-foreground"> (optional)</span>}</p>
                  {!step.done && <p className="text-muted-foreground">{step.text}</p>}</div>
                {step.key === next?.key && <StepAction step={step.key} link={step.link} />}
              </div>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  )
}

function StepAction({ step, link }: { step: string; link: string }) {
  const navigate = useNavigate()
  if (step === 'profile') {
    return <div className="flex flex-wrap gap-2"><UploadButton label="Upload my CV" variant="default" onDone={(item) => navigate(item.text ? `/profile?from=${item.id}` : `/documents/${item.id}`)} />
      <Button asChild variant="outline"><Link to="/profile">Type it in</Link></Button></div>
  }
  if (step === 'sources') return <ChooseCompanies />
  if (step === 'search') return <FirstSearch />
  return <Button asChild size="sm"><Link to={link}>{{ goals: 'Open my profile', automation: 'Open Automation Centre', ai: 'See how' }[step] ?? 'Open'}</Link></Button>
}

function ChooseCompanies() {
  const { data: searches } = useApi<Search[]>('/searches')
  const [draft, setDraft] = useState<Search>()
  const search = draft ?? searches?.[0]
  const save = useChange((body: Search) => api(`/searches/${body.id}`, 'PUT', body), { done: 'Companies saved' })
  if (!search) return null
  const chosen = search.greenhouse_boards.length + search.lever_sites.length
  return (
    <div className="space-y-3">
      <CompanyPicker search={search} toggle={(company: CompanyBoard) => setDraft(withCompany(search, company))} />
      <div className="flex flex-wrap items-center gap-3"><Button size="sm" disabled={!chosen || save.isPending} onClick={() => save.mutate(search)}>Use {chosen || 'these'} {chosen === 1 ? 'company' : 'companies'}</Button>
        <span className="text-xs text-muted-foreground">Any company on Greenhouse or Lever works. Add others on the Discover page. Adzuna and Reed search everywhere, and need a free key.</span></div>
    </div>
  )
}

function FirstSearch() {
  const { data: searches } = useApi<Search[]>('/searches')
  const run = useLatestRun()
  const search = searches?.find((item) => item.usable_sources.length)
  const start = useChange((id: number) => api<Run>('/jobs/search', 'POST', { search_id: id }))
  if (!search) return null
  return (
    <div className="space-y-3">
      <Button size="sm" disabled={start.isPending || run?.status === 'running'} onClick={() => start.mutate(search.id)}>{run?.status === 'running' ? 'Searching' : 'Search now'}</Button>
      {run && <RunStatus run={run} />}
    </div>
  )
}
