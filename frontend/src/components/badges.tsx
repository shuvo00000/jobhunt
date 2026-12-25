import { BadgeCheck, CircleAlert, CircleHelp, CircleX, type LucideIcon } from 'lucide-react'
import { cn } from 'cn'
import type { MatchSummary, Stage } from '@/lib/api'
import { capitalise } from '@/lib/format'

const TONES = {
  good: 'bg-emerald-500/12 text-emerald-800 dark:text-emerald-300',
  bad: 'bg-red-500/12 text-red-800 dark:text-red-300',
  warn: 'bg-amber-500/15 text-amber-900 dark:text-amber-300',
  info: 'bg-sky-500/12 text-sky-800 dark:text-sky-300',
  plain: 'bg-secondary text-secondary-foreground',
}
type Tone = keyof typeof TONES

export function Pill({ tone = 'plain', icon: Icon, children }: { tone?: Tone; icon?: LucideIcon; children: React.ReactNode }) {
  return (
    <span className={cn('inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium whitespace-nowrap', TONES[tone])}>
      {Icon && <Icon className="size-3.5" aria-hidden />}{children}
    </span>
  )
}

const SPONSORSHIP: Record<string, [string, Tone, LucideIcon]> = {
  offers: ['Sponsorship offered', 'good', BadgeCheck],
  refuses: ['No sponsorship', 'bad', CircleX],
  doubtful: ['Sponsorship: read wording', 'warn', CircleAlert],
  unclear: ['Sponsorship not mentioned', 'plain', CircleHelp],
}

export function SponsorshipBadge({ sponsorship, licence }: { sponsorship: string; licence: string }) {
  const entry = SPONSORSHIP[sponsorship]
  return (
    <>
      {entry && <Pill tone={entry[1]} icon={entry[2]}>{entry[0]}</Pill>}
      {licence === 'licensed' && <Pill tone="info" icon={BadgeCheck}>On sponsor register</Pill>}
      {licence === 'agency' && <Pill>Recruiter</Pill>}
    </>
  )
}

export function MatchBadge({ match }: { match: MatchSummary | null }) {
  if (!match) return null
  if (match.score === null) return <Pill>Match: too little information</Pill>
  return <Pill tone={match.score >= 70 ? 'good' : match.score >= 40 ? 'info' : 'plain'}>{match.score}% match</Pill>
}

const STAGE_TONES: Partial<Record<Stage, Tone>> = { offer: 'good', rejected: 'bad', interview: 'info', assessment: 'info' }
export const StageBadge = ({ stage }: { stage: Stage }) => <Pill tone={STAGE_TONES[stage]}>{capitalise(stage)}</Pill>
