import { CircleAlert, LoaderCircle, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { api, jobPath, type AIReview, type AIStatus, type JobDetail } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { useApi, useChange } from '@/lib/hooks'

export function AIReviewCard({ job }: { job: JobDetail }) {
  const { data: status } = useApi<AIStatus>('/ai/status')
  const ask = useChange((again: boolean) => api<JobDetail>(`${jobPath(job.uid)}/analyse`, 'POST', { again }), { done: 'AI review ready' })
  const review = job.ai_review
  const button = status?.ready && job.match && (
    <Button size="sm" variant={review && !review.outdated ? 'outline' : 'default'} disabled={ask.isPending} onClick={() => ask.mutate(!!review && !review.outdated)}>
      {ask.isPending ? <LoaderCircle className="animate-spin" /> : <Sparkles />}
      {ask.isPending ? 'Reading the advert' : review ? 'Review again' : 'Review with AI'}
    </Button>
  )
  return (
    <Card>
      <CardHeader><CardTitle><h2>AI review</h2></CardTitle>{button && <CardAction>{button}</CardAction>}</CardHeader>
      <CardContent className="space-y-4">
        {ask.isPending && <p className="text-muted-foreground" role="status">{status?.local ? 'The model runs on this computer, so this can take a minute or more.' : 'This usually takes a few seconds.'}</p>}
        {review ? <Review review={review} /> : !ask.isPending && <Invitation status={status} hasProfile={!!job.match} />}
      </CardContent>
    </Card>
  )
}

function Invitation({ status, hasProfile }: { status?: AIStatus; hasProfile: boolean }) {
  if (!hasProfile) return <p className="text-muted-foreground"><Link to="/profile" className="text-primary underline">Add your skills or projects</Link> first, so there is something to compare.</p>
  if (!status) return <p className="text-muted-foreground">Looking for a model.</p>
  if (!status.ready) {
    return (
      <div className="space-y-1 text-muted-foreground">
        <p>No AI model is available, so this is optional for now. The match below works without one.</p>
        <p className="break-words">{status.detail}</p>
      </div>
    )
  }
  return (
    <p className="text-muted-foreground">
      Get a written second opinion: why you fit, what is missing, and what to ask. {status.local
        ? `${status.model} runs on this computer, so nothing is sent anywhere.`
        : `Your profile, without contact details, and this advert are sent to ${status.provider}.`}
    </p>
  )
}

function Review({ review }: { review: AIReview }) {
  return (
    <>
      {review.outdated && <p className="flex gap-2 rounded-lg bg-amber-500/15 p-3 text-amber-900 dark:text-amber-300"><CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />Your profile or the advert has changed since this was written.</p>}
      <p className="leading-relaxed">{review.summary}</p>
      {review.strengths.length > 0 && (
        <section className="space-y-3"><h3 className="font-medium">Why you fit</h3>
          <ul className="space-y-3">{review.strengths.map((item, index) => (
            <li key={index} className="border-l-2 border-emerald-500 pl-3"><p>{item.point}</p>
              <p className="mt-0.5 text-xs text-muted-foreground">Advert: "{item.advert_quote}" · {item.profile_quote}</p></li>))}</ul>
        </section>
      )}
      {review.gaps.length > 0 && (
        <section className="space-y-3"><h3 className="font-medium">What is missing</h3>
          <ul className="space-y-3">{review.gaps.map((item, index) => (
            <li key={index} className="border-l-2 border-amber-500 pl-3"><p>{item.point}</p>{item.advice && <p className="text-muted-foreground">{item.advice}</p>}
              <p className="mt-0.5 text-xs text-muted-foreground">Advert: "{item.advert_quote}"</p></li>))}</ul>
        </section>
      )}
      {review.unchecked.length > 0 && <section className="space-y-2"><h3 className="font-medium">Also asked for, only you can judge</h3><ul className="list-disc space-y-1 pl-4 text-muted-foreground">{review.unchecked.map((text) => <li key={text}>{text}</li>)}</ul></section>}
      {review.questions.length > 0 && <section className="space-y-2"><h3 className="font-medium">Questions to ask</h3><ul className="list-disc space-y-1 pl-4">{review.questions.map((text) => <li key={text}>{text}</li>)}</ul></section>}
      <p className="text-xs text-muted-foreground">
        What you meet and what is missing was decided by JobHunt's rules, and the quotes are the real text. {review.model} ({review.provider}) wrote the sentences on {formatDateTime(review.created_at)}.
        {review.replaced > 0 && ` ${review.replaced} ${review.replaced === 1 ? 'was' : 'were'} replaced for claiming something that is not in your profile.`} It does not change the match score, and models make mistakes.
      </p>
    </>
  )
}
