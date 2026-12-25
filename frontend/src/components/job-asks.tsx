import { Check, CircleDashed, X } from 'lucide-react'
import { cn } from 'cn'
import { Pill } from '@/components/badges'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { JobDetail, SkillJudgement } from '@/lib/api'

const LEVELS = [['required', 'Asked for'], ['optional', 'Nice to have'], ['mentioned', 'Only mentioned']] as const
const LOOK = {
  have: [Check, 'text-emerald-600 dark:text-emerald-400', 'You have this'],
  related: [CircleDashed, 'text-amber-600 dark:text-amber-400', 'Close to something you know'],
  missing: [X, 'text-muted-foreground', 'Not in your profile'],
} as const

export function AsksCard({ job }: { job: JobDetail }) {
  const { asks, match } = job
  const skills = match?.skills ?? []
  if (!skills.length && !asks.duties.length && !asks.education && !asks.soft_skills.length) return null
  return (
    <Card>
      <CardHeader><CardTitle><h2>What the job asks for</h2></CardTitle></CardHeader>
      <CardContent className="space-y-5">
        {match && !match.separated && skills.length > 0 && <p className="text-muted-foreground">This advert does not say which skills matter most, so all of them are treated as asked for.</p>}
        {LEVELS.map(([level, title]) => {
          const items = skills.filter((item) => item.level === level)
          return items.length > 0 && (
            <section key={level}><h3 className="mb-2 font-medium">{title}</h3><ul className="space-y-2.5">{items.map((item) => <Skill key={item.skills.join()} item={item} />)}</ul></section>
          )
        })}
        {(asks.education || asks.graduation) && <section><h3 className="mb-1 font-medium">Education</h3>{[asks.education, asks.graduation].filter(Boolean).map((text) => <p key={text} className="text-muted-foreground">{text}</p>)}</section>}
        {asks.duties.length > 0 && <section><h3 className="mb-1 font-medium">What you would do</h3><ul className="list-disc space-y-1 pl-4 text-muted-foreground">{asks.duties.map((text) => <li key={text}>{text}</li>)}</ul></section>}
        {asks.soft_skills.length > 0 && <section><h3 className="mb-2 font-medium">Soft skills</h3><div className="flex flex-wrap gap-1.5">{asks.soft_skills.map((name) => <Pill key={name}>{name}</Pill>)}</div></section>}
      </CardContent>
    </Card>
  )
}

function Skill({ item }: { item: SkillJudgement }) {
  const [Icon, colour, meaning] = LOOK[item.status]
  const evidence = item.status === 'have' ? `Shown in: ${item.evidence.join(', ')}` : item.evidence[0]
  return (
    <li className="flex gap-2.5">
      <Icon className={cn('mt-0.5 size-4 shrink-0', colour)} aria-label={meaning} />
      <div className="min-w-0">
        <p className="font-medium">{item.skills.length > 1 && <span className="font-normal text-muted-foreground">Any of </span>}{item.skills.join(', ')}
          {item.skills.length > 1 && item.matched.length > 0 && <span className="font-normal text-muted-foreground"> (you have {item.matched.join(', ')})</span>}</p>
        {evidence && <p className="text-xs">{evidence}</p>}
        <p className="text-xs break-words text-muted-foreground">"{item.sentence.length > 220 ? `${item.sentence.slice(0, 217)}...` : item.sentence}"</p>
      </div>
    </li>
  )
}
