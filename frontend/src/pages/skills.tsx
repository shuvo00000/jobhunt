import { GraduationCap, UserRound } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Empty, Failed, Loading, PageHeader } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { jobPath, type Profile, type SkillGaps } from '@/lib/api'
import { useApi } from '@/lib/hooks'

export function SkillsPage() {
  const { data, error, refetch } = useApi<SkillGaps>('/skills/gaps')
  const { data: profile } = useApi<Profile>('/profile')
  if (error) return <Failed error={error} retry={refetch} />
  if (!data || !profile) return <Loading />
  const started = profile.skills.length || profile.projects.length || profile.employment.length
  return (
    <>
      <PageHeader title="Skill Gaps" description={data.considered
        ? `What to learn next, counted from the ${data.considered} open, saved or tracked jobs that already suit you. Jobs that are far from your profile are left out.`
        : 'What to learn next, counted from the jobs that suit you.'} />
      {!started ? (
        <Empty icon={UserRound} title="Your profile has no skills yet" action={<Button asChild><Link to="/profile">Set up my profile</Link></Button>}>Gaps are found by comparing adverts with your profile.</Empty>
      ) : !data.considered ? (
        <Empty icon={GraduationCap} title="No suitable jobs to learn from yet" action={<Button asChild><Link to="/jobs">Discover jobs</Link></Button>}>Run a search first. The more jobs you have, the more useful this is.</Empty>
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-[1fr_20rem]">
          <Card>
            <CardHeader><CardTitle><h2>Learn next</h2></CardTitle></CardHeader>
            <CardContent>
              {data.gaps.length ? (
                <ol className="divide-y">
                  {data.gaps.map((gap, index) => (
                    <li key={gap.skill} className="flex gap-4 py-3.5 first:pt-0 last:pb-0">
                      <span className="w-5 shrink-0 text-right text-muted-foreground tabular-nums">{index + 1}</span>
                      <div className="min-w-0 space-y-1">
                        <h3 className="font-medium">{gap.skill}</h3>
                        <p>{gap.reason}</p>
                        <p className="text-xs text-muted-foreground">For example: {gap.jobs.map((job, place) => (
                          <span key={job.uid}>{place > 0 && ', '}<Link className="underline hover:text-primary" to={jobPath(job.uid)}>{job.title}</Link></span>))}</p>
                      </div>
                    </li>
                  ))}
                </ol>
              ) : <p className="text-muted-foreground">Your profile covers every skill these jobs name.</p>}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle><h2>What already helps you</h2></CardTitle></CardHeader>
            <CardContent className="space-y-3">
              {data.strengths.length ? (
                <ul className="space-y-2">
                  {data.strengths.map((item) => (
                    <li key={item.skill}><div className="flex justify-between gap-3"><span className="font-medium">{item.skill}</span><span className="text-muted-foreground">{item.jobs} {item.jobs === 1 ? 'job' : 'jobs'}</span></div>
                      {!item.shown && <p className="text-xs text-amber-800 dark:text-amber-300">Not shown by any project or job in your profile</p>}</li>
                  ))}
                </ul>
              ) : <p className="text-muted-foreground">None of your skills is named in these jobs.</p>}
            </CardContent>
          </Card>
        </div>
      )}
    </>
  )
}
