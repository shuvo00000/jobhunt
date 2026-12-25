import { ArrowLeft, Check, LoaderCircle, Trash2, X } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { cn } from 'cn'
import { Pill } from '@/components/badges'
import { Failed, Loading } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { api, jobPath, type AIStatus, type PracticeDetail, type PracticeQuestion } from '@/lib/api'
import { useApi, useChange } from '@/lib/hooks'

const KIND = { technical: 'Technical', behavioural: 'Behavioural', project: 'About you' }

export function InterviewPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const { data, error, refetch } = useApi<PracticeDetail>(`/interviews/${encodeURIComponent(id)}`)
  const [place, setPlace] = useState<number>()
  const [sure, setSure] = useState(false)
  const remove = useChange(() => api(`/interviews/${id}`, 'DELETE'), { done: 'Deleted', onSuccess: () => navigate('/interviews', { replace: true }) })
  if (error) return <Failed error={error} retry={refetch} />
  if (!data) return <Loading />
  const first = data.questions.findIndex((item) => !item.feedback)
  const at = place ?? (first < 0 ? 0 : first)
  const question = data.questions[at]
  const { result } = data
  return (
    <>
      <Button asChild variant="ghost" size="sm"><Link to="/interviews"><ArrowLeft /> Interview Preparation</Link></Button>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div><h1 className="text-2xl font-semibold tracking-tight">{data.title}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{result.answered} of {result.total} answered{result.average !== null && ` · average ${result.average} out of 5`}</p></div>
        <div className="flex gap-2">{data.job_uid && <Button asChild variant="outline"><Link to={jobPath(data.job_uid)}>Open job</Link></Button>}
          <Button variant={sure ? 'destructive' : 'ghost'} disabled={remove.isPending} onBlur={() => setSure(false)} onClick={() => (sure ? remove.mutate(undefined) : setSure(true))}><Trash2 /> {sure ? 'Delete for good' : 'Delete'}</Button></div>
      </header>
      {data.finished_at && (
        <Card><CardHeader><CardTitle><h2>How it went</h2></CardTitle></CardHeader><CardContent className="space-y-2 text-sm">
          <p>{Object.entries(result.by_kind).map(([kind, score]) => `${KIND[kind as keyof typeof KIND]}: ${score} out of 5`).join(' · ')}</p>
          <p className="text-muted-foreground">{result.practise.length ? `Practise these again: ${result.practise.join(', ')}.` : 'No answer scored low. Try a session with other questions.'}</p></CardContent></Card>
      )}
      <nav aria-label="Questions" className="flex flex-wrap gap-1.5">
        {data.questions.map((item, index) => (
          <Button key={item.id} size="icon-sm" variant={index === at ? 'default' : item.feedback ? 'secondary' : 'outline'} aria-current={index === at ? 'step' : undefined} aria-label={`Question ${index + 1}${item.feedback ? ', answered' : ''}`} onClick={() => setPlace(index)}>{index + 1}</Button>
        ))}
      </nav>
      <Question key={question.id} session={data.id} question={question} answered={() => setPlace(at)} next={at + 1 < data.questions.length ? () => setPlace(at + 1) : undefined} />
    </>
  )
}

function Question({ session, question, answered, next }: { session: number; question: PracticeQuestion; answered: () => void; next?: () => void }) {
  const { data: ai } = useApi<AIStatus>('/ai/status')
  const [text, setText] = useState(question.answer)
  const [wantsAI, setWantsAI] = useState(false)
  const send = useChange(() => api<PracticeDetail>(`/interviews/${session}/questions/${question.id}`, 'POST', { answer: text, use_ai: wantsAI && !!ai?.ready }), { onSuccess: answered })
  const words = text.split(/\s+/).filter(Boolean).length
  const given = question.feedback
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[1fr_22rem]">
      <Card>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-1.5"><Pill>{KIND[question.kind]}</Pill><Pill>{question.skill}</Pill>{question.written_by && <Pill>From {question.written_by}</Pill>}</div>
          <h2 className="text-lg leading-snug font-medium">{question.text}</h2>
          {question.outline.length > 0 && <details className="text-sm"><summary className="cursor-pointer font-medium">Help me start, from my profile</summary><ul className="mt-2 space-y-1 text-muted-foreground">{question.outline.map((line) => <li key={line}>{line}</li>)}</ul></details>}
          <form className="space-y-3" onSubmit={(event) => { event.preventDefault(); send.mutate(undefined) }}>
            <Textarea aria-label="Your answer" className="min-h-48" maxLength={6000} placeholder="Answer as you would say it out loud" value={text} onChange={(event) => setText(event.target.value)} />
            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit" disabled={!text.trim() || send.isPending}>{send.isPending && <LoaderCircle className="animate-spin" />}{given ? 'Check again' : 'Get feedback'}</Button>
              {next && <Button type="button" variant="outline" onClick={next}>{given ? 'Next question' : 'Skip'}</Button>}
              <span className="text-xs text-muted-foreground">{words} words, about {Math.max(1, Math.round((words / 130) * 60))} seconds of speaking</span>
              {ai?.ready && <label className="ml-auto flex items-center gap-2 text-sm">Comment from AI<Switch aria-label="Comment from AI" checked={wantsAI} onCheckedChange={setWantsAI} /></label>}
            </div>
            {send.isPending && wantsAI && <p role="status" className="text-sm text-muted-foreground">{ai?.model} is reading your answer.</p>}
          </form>
        </CardContent>
      </Card>
      <Card aria-live="polite">
        <CardHeader><CardTitle><h2>Feedback</h2></CardTitle></CardHeader>
        <CardContent className="space-y-4 text-sm">
          {!given ? <p className="text-muted-foreground">Answer first. You will see what you covered, what you left out, and how to improve it.</p> : (
            <>
              {given.score !== null && <p><span className="text-3xl font-semibold">{given.score}</span> <span className="text-muted-foreground">out of 5</span></p>}
              <ul className="space-y-1.5">
                {given.good.map((item) => <li key={item} className="flex gap-2"><Check className="mt-0.5 size-4 shrink-0 text-emerald-600 dark:text-emerald-400" aria-label="Covered" />{item}</li>)}
                {given.missing.map((item) => <li key={item} className="flex gap-2 text-muted-foreground"><X className="mt-0.5 size-4 shrink-0" aria-label="Not mentioned" />{item}</li>)}
              </ul>
              {given.tips.length > 0 && <ul className="list-disc space-y-1 pl-4">{given.tips.map((item) => <li key={item}>{item}</li>)}</ul>}
              {given.comment && <div className={cn('space-y-2 border-l-2 border-primary pl-3')}><p>{given.comment}</p>{given.follow_up && <p className="font-medium">They might ask next: {given.follow_up}</p>}<p className="text-xs text-muted-foreground">From {given.comment_by}. It can be wrong about technical details.</p></div>}
              <p className="text-xs text-muted-foreground">{given.score === null ? 'This question has no list of points, so it has no score.' : 'The score counts which points you mentioned. It cannot tell whether they are explained correctly.'}</p>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
