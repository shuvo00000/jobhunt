import { FileQuestion } from 'lucide-react'
import { lazy, type ComponentType } from 'react'
import { Link, Route, Routes } from 'react-router-dom'
import { Empty } from '@/components/common'
import { Layout } from '@/components/layout'

/** Load a page when it is opened. Most pages export themselves by name. */
function page<Name extends string>(load: () => Promise<Record<Name, ComponentType>>, name: Name) {
  return lazy(async () => ({ default: (await load())[name] }))
}

const PAGES: [string, ComponentType][] = [
  ['jobs', page(() => import('@/pages/discover'), 'DiscoverPage')], ['jobs/:uid', page(() => import('@/pages/job'), 'JobPage')],
  ['recommended', page(() => import('@/pages/job-lists'), 'RecommendedPage')], ['saved', page(() => import('@/pages/job-lists'), 'SavedPage')],
  ['applications', page(() => import('@/pages/applications'), 'ApplicationsPage')], ['applications/:uid', page(() => import('@/pages/application'), 'ApplicationPage')],
  ['assistant', page(() => import('@/pages/assistant'), 'AssistantPage')], ['profile', page(() => import('@/pages/profile'), 'ProfilePage')],
  ['documents', page(() => import('@/pages/documents'), 'DocumentsPage')], ['documents/:id', page(() => import('@/pages/document'), 'DocumentPage')],
  ['skills', page(() => import('@/pages/skills'), 'SkillsPage')], ['interviews', page(() => import('@/pages/interviews'), 'InterviewsPage')],
  ['interviews/:id', page(() => import('@/pages/interview'), 'InterviewPage')], ['analytics', page(() => import('@/pages/analytics'), 'default')],
  ['automation', page(() => import('@/pages/automation'), 'AutomationPage')], ['settings', page(() => import('@/pages/settings'), 'SettingsPage')],
]
const OverviewPage = page(() => import('@/pages/overview'), 'default')
const AssistantPage = PAGES.find(([path]) => path === 'assistant')![1]

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<OverviewPage />} />
        {PAGES.map(([path, Page]) => <Route key={path} path={path} element={<Page />} />)}
        <Route path="assistant/:id" element={<AssistantPage />} />
        <Route path="*" element={<Empty icon={FileQuestion} title="Page not found" action={<Link className="text-primary underline" to="/">Go to the overview</Link>} />} />
      </Route>
    </Routes>
  )
}
