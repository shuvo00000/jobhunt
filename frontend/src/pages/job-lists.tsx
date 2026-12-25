import { Bookmark, Sparkles, UserRound } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Empty, Failed, Loading, PageHeader } from '@/components/common'
import { JobResults } from '@/components/job-results'
import { Button } from '@/components/ui/button'
import type { Profile } from '@/lib/api'
import { useApi } from '@/lib/hooks'

const discover = <Button asChild><Link to="/jobs">Discover jobs</Link></Button>

export function SavedPage() {
  return (
    <>
      <PageHeader title="Saved Jobs" description="Jobs you bookmarked to come back to. Shortlist one when you decide to apply." />
      <JobResults filters={{ view: 'saved' }} empty={<Empty icon={Bookmark} title="No saved jobs" action={discover}>Use the bookmark on any job to keep it here.</Empty>} />
    </>
  )
}

export function RecommendedPage() {
  const { data: profile, error, refetch } = useApi<Profile>('/profile')
  if (error) return <Failed error={error} retry={refetch} />
  if (!profile) return <Loading />
  return (
    <>
      <PageHeader title="Recommended Jobs" description="New jobs, best match first. Open one to see how its score was worked out." />
      {profile.skills.length || profile.projects.length || profile.employment.length
        ? <JobResults filters={{ sort: 'match' }} empty={<Empty icon={Sparkles} title="No new jobs to rank" action={discover} />} />
        : <Empty icon={UserRound} title="Your profile has no skills yet" action={<Button asChild><Link to="/profile">Set up my profile</Link></Button>}>
            Recommendations compare each advert with your skills, projects and education. Nothing is sent anywhere.
          </Empty>}
    </>
  )
}
