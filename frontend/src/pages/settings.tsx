import { useState, type ReactNode } from 'react'
import { Pill } from '@/components/badges'
import { Failed, Loading, PageHeader } from '@/components/common'
import { Backups, Problems } from '@/components/system-settings'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { api, type AIStatus, type EmployerCheck, type Settings } from '@/lib/api'
import { formatDateTime, sourceName } from '@/lib/format'
import { useApi, useChange } from '@/lib/hooks'

export function SettingsPage() {
  const { data, error, refetch } = useApi<Settings>('/settings')
  if (error) return <Failed error={error} retry={refetch} />
  if (!data) return <Loading />
  return (
    <>
      <PageHeader title="Settings" description="Keys are read from the .env file and never shown here. Restart JobHunt after you change that file." />
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Section title="Job sources">
          <ul className="space-y-3">
            {data.sources.map((source) => (
              <li key={source.name} className="flex items-center justify-between gap-3">
                <span>{sourceName(source.name)}<span className="block text-xs text-muted-foreground">{source.needs.length ? source.needs.join(', ') : 'No key needed. Add boards to a search.'}</span></span>
                <Pill tone={source.ready ? 'good' : 'warn'}>{source.ready ? 'Ready' : 'Needs a key'}</Pill>
              </li>
            ))}
          </ul>
        </Section>
        <Section title="Sponsor register">
          <p className="text-muted-foreground">
            {data.register_downloaded_at
              ? `${data.register_employers?.toLocaleString('en-GB')} licensed Skilled Worker employers. Downloaded ${formatDateTime(data.register_downloaded_at)}, and refreshed weekly.`
              : 'Not downloaded yet. It is fetched from GOV.UK (about 10 MB) with your first search or lookup.'}
          </p>
          <EmployerLookup />
        </Section>
        <AISection />
        <Section title="Backups"><Backups /></Section>
        <Section title="Problems"><Problems /></Section>
        <Section title="This installation">
          <dl className="space-y-2">
            <div><dt className="text-muted-foreground">Database</dt><dd className="break-all">{data.database}</dd></div>
            <div><dt className="text-muted-foreground">Remind me about silent applications after</dt><dd>{data.follow_up_days} days (FOLLOW_UP_DAYS in .env)</dd></div>
          </dl>
        </Section>
      </div>
    </>
  )
}

const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <Card><CardHeader><CardTitle><h2>{title}</h2></CardTitle></CardHeader><CardContent className="space-y-4">{children}</CardContent></Card>
)

function AISection() {
  const { data, error, refetch, isFetching } = useApi<AIStatus>('/ai/status')
  return (
    <Section title="AI">
      {error ? <Failed error={error} retry={refetch} /> : !data ? <p className="text-muted-foreground">Looking for a model</p> : (
        <>
          <div className="flex items-center justify-between gap-3">
            <span>{data.provider === 'None' ? 'No AI' : data.provider}
              {data.provider !== 'None' && <span className="block text-xs text-muted-foreground">{data.model || 'No model'} · {data.local ? 'on this computer, free' : 'external: your profile and the advert are sent to it'}</span>}
            </span>
            <Pill tone={data.ready ? 'good' : 'warn'}>{data.ready ? 'Ready' : 'Not available'}</Pill>
          </div>
          {!data.ready && <p className="break-words">{data.detail}</p>}
          <ul className="space-y-1.5 text-muted-foreground">
            <li>Job reviews, and rewording of CVs and letters: {data.ready ? 'available' : 'need a model'}</li>
            <li>Match scores, sponsorship checks and skill gaps: always available, no AI needed</li>
          </ul>
          <Button size="sm" variant="outline" disabled={isFetching} onClick={() => void refetch()}>Check again</Button>
          <p className="text-xs text-muted-foreground">AI_PROVIDER in .env can be auto, ollama, anthropic or off. A paid service is only used if you choose it there.</p>
        </>
      )}
    </Section>
  )
}

function EmployerLookup() {
  const [name, setName] = useState('')
  const [result, setResult] = useState<EmployerCheck>()
  const check = useChange((company: string) => api<EmployerCheck>(`/sponsors/check?${new URLSearchParams({ company })}`), { onSuccess: setResult })
  return (
    <form className="space-y-3" onSubmit={(event) => { event.preventDefault(); check.mutate(name.trim()) }}>
      <div className="flex gap-2">
        <Input aria-label="Employer name" placeholder="Look up an employer" required minLength={2} maxLength={200} value={name} onChange={(event) => setName(event.target.value)} />
        <Button type="submit" variant="secondary" disabled={check.isPending}>{check.isPending ? 'Checking' : 'Check'}</Button>
      </div>
      {result && <div role="status"><p className="font-medium">{result.company}: {result.label}</p>{result.names && <p className="text-muted-foreground">{result.names}</p>}
        {result.problem && <p className="text-amber-800 dark:text-amber-300">{result.problem}</p>}</div>}
    </form>
  )
}
