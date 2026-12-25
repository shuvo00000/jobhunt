import { useQueryClient } from '@tanstack/react-query'
import { Bot, LoaderCircle, Plus, SendHorizontal, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { cn } from 'cn'
import { MatchBadge, SponsorshipBadge, StageBadge } from '@/components/badges'
import { Failed, Loading, PageHeader } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Textarea } from '@/components/ui/textarea'
import { api, jobPath, STAGES, type AIStatus, type ChatCard, type ChatMessage, type Conversation, type ConversationDetail, type JobDetail, type Stage } from '@/lib/api'
import { useApi, useChange } from '@/lib/hooks'

const EXAMPLES = ['Which jobs are my strongest matches?', 'Find graduate software jobs in London', 'Which skills am I missing?', 'What should I focus on this week?', 'Which applications need following up?']
const ABOUT_JOB = ['Why is this job suitable for me?', 'Which skills am I missing for this job?', 'Does it sponsor visas?', 'Write a cover letter for this job', 'Prepare me for this interview']

export function AssistantPage() {
  const { id } = useParams()
  const [params] = useSearchParams()
  const jobUid = params.get('job')
  const navigate = useNavigate()
  const { data: past } = useApi<Conversation[]>('/assistant/conversations')
  const { data: ai } = useApi<AIStatus>('/ai/status')
  const current = useApi<ConversationDetail>(`/assistant/conversations/${id}`, { enabled: !!id })
  const { data: job } = useApi<JobDetail>(jobPath(jobUid ?? ''), { enabled: !!jobUid && !id })
  return (
    <>
      <PageHeader title="AI Assistant" description="Ask about your jobs, applications and skills. Answers come from your own data, and nothing changes until you confirm it.">
        <Button variant="outline" onClick={() => navigate('/assistant')}><Plus /> New conversation</Button>
      </PageHeader>
      <div className="grid items-start gap-6 lg:grid-cols-[1fr_15rem]">
        {current.error ? <Failed error={current.error} retry={() => void current.refetch()} /> : id && !current.data ? <Loading rows={2} />
          : <Chat key={id ?? `new-${jobUid ?? ''}`} conversation={id ? current.data : undefined} jobUid={id ? null : jobUid} jobName={job ? [job.title, job.company].filter(Boolean).join(' at ') : ''} />}
        <aside className="space-y-4 text-sm">
          <p className="text-muted-foreground">{ai?.ready ? `Common questions are answered at once. For anything else, ${ai.model} helps, which takes up to a minute.` : 'Common questions work without AI. Open questions need a model, and none is available.'}</p>
          {!!past?.length && <nav aria-label="Earlier conversations"><h2 className="mb-2 font-medium">Earlier</h2>
            <ul className="space-y-1">{past.slice(0, 12).map((item) => <li key={item.id}><Link to={`/assistant/${item.id}`} aria-current={String(item.id) === id ? 'page' : undefined}
              className={cn('block truncate rounded-md px-2 py-1 text-muted-foreground hover:bg-muted hover:text-foreground', String(item.id) === id && 'bg-muted text-foreground')}>{item.title}</Link></li>)}</ul></nav>}
        </aside>
      </div>
    </>
  )
}

function Chat({ conversation, jobUid, jobName }: { conversation?: ConversationDetail; jobUid: string | null; jobName: string }) {
  const navigate = useNavigate()
  const client = useQueryClient()
  const [text, setText] = useState('')
  const [sent, setSent] = useState('')
  const end = useRef<HTMLDivElement>(null)
  const messages = conversation?.messages ?? []
  const send = useChange((body: string) => api<ConversationDetail>('/assistant/messages', 'POST', { text: body, conversation_id: conversation?.id ?? null, job_uid: jobUid }), {
    onSuccess: (result) => {
      setSent('')
      client.setQueryData([`/assistant/conversations/${result.id}`], result)
      if (!conversation) navigate(`/assistant/${result.id}`, { replace: true })
    },
  })
  const remove = useChange(() => api(`/assistant/conversations/${conversation?.id}`, 'DELETE'), { done: 'Conversation deleted', onSuccess: () => navigate('/assistant', { replace: true }) })
  useEffect(() => {
    // The braces matter: newer browsers return a promise here, and React would call it as a clean-up.
    void end.current?.scrollIntoView?.({ block: 'nearest' })
  }, [messages.length, sent])
  const ask = (body: string) => {
    if (!body.trim() || send.isPending) return
    setSent(body.trim())
    setText('')
    send.mutate(body.trim(), { onError: () => { setText(body); setSent('') } })
  }
  const focus = conversation?.focus || jobName
  return (
    <Card>
      <CardContent className="flex min-h-[60svh] flex-col gap-4">
        {focus && <div className="flex items-center justify-between gap-2 border-b pb-3 text-sm text-muted-foreground"><span>"This job" means {focus}</span>
          {conversation && <Button size="sm" variant="ghost" disabled={remove.isPending} onClick={() => remove.mutate(undefined)}><Trash2 /> Delete</Button>}</div>}
        <div className="grow space-y-5" aria-live="polite">
          {!messages.length && !sent && (
            <div className="space-y-3 py-6 text-center text-sm">
              <Bot className="mx-auto size-7 text-muted-foreground" aria-hidden />
              <p className="font-medium">What would you like to know?</p>
              <Suggestions items={jobUid ? ABOUT_JOB : EXAMPLES} ask={ask} />
            </div>
          )}
          {messages.map((message) => <Message key={message.id} message={message} ask={ask} />)}
          {sent && <><p className="ml-auto w-fit max-w-[85%] rounded-xl bg-primary px-3.5 py-2 text-sm whitespace-pre-line text-primary-foreground">{sent}</p>
            <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground"><LoaderCircle className="size-4 animate-spin" aria-hidden />Looking</p></>}
          <div ref={end} />
        </div>
        <form className="flex items-end gap-2" onSubmit={(event: FormEvent) => { event.preventDefault(); ask(text) }}>
          <Textarea aria-label="Your question" placeholder="Ask something" maxLength={2000} rows={1} className="max-h-40 min-h-10" value={text} onChange={(event) => setText(event.target.value)}
            onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); ask(text) } }} />
          <Button type="submit" size="icon-lg" aria-label="Send" disabled={!text.trim() || send.isPending}><SendHorizontal /></Button>
        </form>
      </CardContent>
    </Card>
  )
}

function Message({ message, ask }: { message: ChatMessage; ask: (text: string) => void }) {
  if (message.role === 'you') return <p className="ml-auto w-fit max-w-[85%] rounded-xl bg-primary px-3.5 py-2 text-sm whitespace-pre-line text-primary-foreground">{message.text}</p>
  return (
    <div className="max-w-[95%] space-y-3 text-sm">
      <p className="leading-relaxed whitespace-pre-line">{message.text}</p>
      {message.cards.map((card, index) => <CardView key={index} card={card} ask={ask} />)}
      {message.action && <Action message={message} />}
      {message.written_by !== 'rules' && <p className="text-xs text-muted-foreground">Written by {message.written_by}. It can be wrong, so check anything important.</p>}
    </div>
  )
}

function Suggestions({ items, ask }: { items: string[]; ask: (text: string) => void }) {
  return <div className="flex flex-wrap justify-center gap-2">{items.map((item) => <Button key={item} size="sm" variant="outline" className="h-auto py-1.5 whitespace-normal" onClick={() => ask(item)}>{item}</Button>)}</div>
}

function CardView({ card, ask }: { card: ChatCard; ask: (text: string) => void }) {
  if (card.type === 'suggestions') return <Suggestions items={card.items} ask={ask} />
  if (card.type === 'link') return <Button asChild size="sm" variant="outline"><Link to={card.to}>{card.label}</Link></Button>
  if (card.type === 'list') {
    if (!card.items.length) return null
    return <section>{card.title && <h3 className="mb-1 font-medium">{card.title}</h3>}<ul className="list-disc space-y-1 pl-5 text-muted-foreground">
      {card.items.map((item) => <li key={item.text}>{item.to ? <Link className="hover:text-primary hover:underline" to={item.to}>{item.text}</Link> : item.text}</li>)}</ul></section>
  }
  return (
    <ol className="space-y-2">
      {card.jobs.map((job, index) => (
        <li key={job.uid} className="rounded-lg border p-3">
          <p><span className="text-muted-foreground">{index + 1}.</span> <Link className="font-medium hover:text-primary hover:underline" to={jobPath(job.uid)}>{job.title}</Link> <span className="text-muted-foreground">{[job.company, job.location].filter(Boolean).join(' · ')}</span></p>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {STAGES.includes(job.status as Stage) && <StageBadge stage={job.status as Stage} />}
            {job.score !== null && <MatchBadge match={{ score: job.score, coverage: 100, why: '' }} />}
            <SponsorshipBadge sponsorship={job.sponsorship} licence={job.licence} />
          </div>
          {job.why && <p className="mt-1.5 text-xs text-muted-foreground">{job.why}</p>}
        </li>
      ))}
    </ol>
  )
}

function Action({ message }: { message: ChatMessage }) {
  const action = message.action!
  const answer = useChange((confirm: boolean) => api<ConversationDetail>(`/assistant/messages/${message.id}/action`, 'POST', { confirm }))
  if (action.status !== 'offered') {
    return <p className={cn('flex flex-wrap items-center gap-3 rounded-lg border p-3', action.status === 'failed' && 'border-destructive/50')}><span>{action.result}</span>{action.to && <Button asChild size="sm" variant="secondary"><Link to={action.to}>Open</Link></Button>}</p>
  }
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border p-3">
      <Button size="sm" disabled={answer.isPending} onClick={() => answer.mutate(true)}>{answer.isPending && <LoaderCircle className="animate-spin" />}{action.label}</Button>
      <Button size="sm" variant="ghost" disabled={answer.isPending} onClick={() => answer.mutate(false)}>No</Button>
      {answer.isPending && action.kind === 'draft' && <span role="status" className="text-xs text-muted-foreground">Writing. This can take a minute.</span>}
    </div>
  )
}
