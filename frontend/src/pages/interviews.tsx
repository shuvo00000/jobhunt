import { MessagesSquare, Plus, UserRound } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Pill } from '@/components/badges'
import { Choice, Empty, Failed, Loading, PageHeader } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Switch } from '@/components/ui/switch'
import { api, jobPath, type AIStatus, type Application, type InterviewGuide, type JobDetail, type PracticeDetail, type PracticeSummary } from '@/lib/api'
import { formatDate } from '@/lib/format'
import { useApi, useChange } from '@/lib/hooks'

const KINDS = [['technical', 'Technical'], ['behavioural', 'Behavioural'], ['project', 'Your projects and motivation']] as const

export function InterviewsPage() {
  const [params, setParams] = useSearchParams()
  const uid = params.get('job') ?? ''
  const { data: sessions, error, refetch } = useApi<PracticeSummary[]>('/interviews')
  const { data: applications } = useApi<Application[]>('/applications?sort=moved')
  const { data: job } = useApi<JobDetail>(jobPath(uid), { enabled: !!uid })
  if (error) return <Failed error={error} retry={refetch} />
  if (!sessions) return <Loading />
  const options = (applications ?? []).map((item): [string, string] => [item.uid, `${item.title}${item.company ? ` at ${item.company}` : ''}`])
  if (job && !options.some(([key]) => key === job.uid)) options.unshift([job.uid, `${job.title}${job.company ? ` at ${job.company}` : ''}`])
  return (
    <>
      <PageHeader title="Interview Preparation" description="Practise with questions chosen from the job and from your profile. Your answers stay on this computer." />
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Start uid={uid} options={options} choose={(next) => setParams(next ? { job: next } : {}, { replace: true })} />
        <Card>
          <CardHeader><CardTitle><h2>Your practice interviews</h2></CardTitle></CardHeader>
          <CardContent>{sessions.length ? (
            <ul className="divide-y">{sessions.map((item) => (
              <li key={item.id} className="flex items-start justify-between gap-3 py-3 text-sm first:pt-0 last:pb-0">
                <div className="min-w-0"><Link className="font-medium hover:text-primary hover:underline" to={`/interviews/${item.id}`}>{item.title}</Link>
                  <p className="text-muted-foreground">{formatDate(item.created_at)} · {item.result.answered} of {item.result.total} answered</p></div>
                {item.result.average !== null && <Pill tone={item.result.average >= 4 ? 'good' : item.result.average >= 3 ? 'info' : 'warn'}>{item.result.average} / 5</Pill>}
              </li>))}</ul>
          ) : <Empty icon={MessagesSquare} title="No practice yet">Start one on this page. Eight questions take about twenty minutes.</Empty>}</CardContent>
        </Card>
      </div>
      {uid && <Guide uid={uid} />}
    </>
  )
}

function Start({ uid, options, choose }: { uid: string; options: [string, string][]; choose: (uid: string) => void }) {
  const navigate = useNavigate()
  const { data: ai } = useApi<AIStatus>('/ai/status')
  const [kinds, setKinds] = useState<string[]>(KINDS.map(([key]) => key))
  const [count, setCount] = useState('8')
  const [wantsAI, setWantsAI] = useState(false)
  const start = useChange(() => api<PracticeDetail>('/interviews', 'POST', { job_uid: uid || null, kinds, count: Number(count), use_ai: wantsAI && !!ai?.ready && !!uid }), { onSuccess: (made) => navigate(`/interviews/${made.id}`) })
  return (
    <Card>
      <CardHeader><CardTitle><h2>Start a practice interview</h2></CardTitle></CardHeader>
      <CardContent className="space-y-4 text-sm">
        <Choice label="Job" any="General practice, from my profile" value={uid} onChange={choose} options={options} />
        <fieldset className="space-y-2"><legend className="mb-1 font-medium">Questions about</legend>
          {KINDS.map(([key, label]) => <label key={key} className="flex items-center justify-between gap-3">{label}<Switch aria-label={label} checked={kinds.includes(key)} onCheckedChange={(on) => setKinds(on ? [...kinds, key] : kinds.filter((item) => item !== key))} /></label>)}
        </fieldset>
        <Choice label="How many" value={count} onChange={setCount} options={[['4', '4 questions, about 10 minutes'], ['8', '8 questions, about 20 minutes'], ['12', '12 questions, about 30 minutes']]} />
        {ai?.ready && uid && <label className="flex items-center justify-between gap-3"><span>Add questions with AI<span className="block text-xs text-muted-foreground">Up to 3 more about this advert, from {ai.model}. Takes about half a minute.</span></span><Switch aria-label="Add questions with AI" checked={wantsAI} onCheckedChange={setWantsAI} /></label>}
        <Button disabled={!kinds.length || start.isPending} onClick={() => start.mutate(undefined)}><Plus /> {start.isPending ? 'Choosing questions' : 'Start'}</Button>
      </CardContent>
    </Card>
  )
}

const STATUS = { have: ['good', 'You have this'], related: ['info', 'Close to something you know'], missing: ['warn', 'Not in your profile'] } as const

function Guide({ uid }: { uid: string }) {
  const { data, error } = useApi<InterviewGuide>(`${jobPath(uid)}/interview`)
  if (error) return <Empty icon={UserRound} title={error.message} action={<Button asChild><Link to="/profile">Set up my profile</Link></Button>} />
  if (!data) return <Loading rows={2} />
  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <Card><CardHeader><CardTitle><h2>What to revise for this job</h2></CardTitle></CardHeader>
        <CardContent>{data.topics.length ? (
          <ul className="space-y-4 text-sm">{data.topics.map((topic) => (
            <li key={topic.skill} className="space-y-1"><p className="flex flex-wrap items-center gap-2 font-medium">{topic.skill}<Pill tone={STATUS[topic.status][0]}>{STATUS[topic.status][1]}</Pill></p>
              {topic.practice.length > 0 && <ul className="list-disc pl-5">{topic.practice.map((text) => <li key={text}>{text}</li>)}</ul>}
              <p className="text-xs break-words text-muted-foreground">"{topic.sentence.slice(0, 220)}"</p></li>))}</ul>
        ) : <p className="text-sm text-muted-foreground">This advert names no technical skill that JobHunt recognises.</p>}</CardContent></Card>
      <div className="space-y-6">
        <Card><CardHeader><CardTitle><h2>Projects to bring up</h2></CardTitle></CardHeader><CardContent className="text-sm">
          {data.projects.length ? <ul className="space-y-2">{data.projects.map((item) => <li key={item.name}><span className="font-medium">{item.name}</span><span className="text-muted-foreground"> shows {item.skills.join(', ')}</span></li>)}</ul>
            : <p className="text-muted-foreground">None of your projects or jobs shows a skill from this advert yet.</p>}</CardContent></Card>
        <Card><CardHeader><CardTitle><h2>Questions to ask them</h2></CardTitle></CardHeader><CardContent><ul className="list-disc space-y-1.5 pl-5 text-sm">{data.ask_them.map((text) => <li key={text}>{text}</li>)}</ul></CardContent></Card>
      </div>
    </div>
  )
}
