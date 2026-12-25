import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import { TagInput } from './components/common'
import type { Profile } from './lib/api'
import { addFromCV } from './pages/profile'

const job = {
  uid: 'greenhouse:acme:1', source: 'greenhouse', title: 'Graduate Developer', company: 'Acme', location: 'London', url: 'https://example.test/1',
  posted: '2026-12-01', closes: '', salary: '', status: 'new', saved: false, first_seen: '2026-12-02T09:00:00', level: 'graduate', work_mode: '',
  employment_type: '', sponsorship: 'unclear', licence: 'licensed', full_text: true, hidden_reason: '', match: { score: 72, coverage: 85, why: 'You have Python.' },
}
const detail = {
  ...job, description: 'Python and <img src=x onerror=alert(1)>', last_seen_at: null, ai_score: null, ai_verdict: '',
  ai_review: null as unknown, asks: { duties: ['Build services.'], soft_skills: ['Teamwork'], education: '', graduation: '' },
  match: { score: 72, coverage: 85, why: 'You have Python.', blockers: [], separated: true, partial_text: false,
    skills: [{ skills: ['Java', 'Python'], matched: ['Python'], level: 'required', status: 'have', evidence: ['Shop API'], sentence: 'Java or Python.' },
      { skills: ['Docker'], matched: [], level: 'optional', status: 'missing', evidence: [], sentence: 'Docker is a plus.' }],
    parts: [{ key: 'skills', label: 'Technical skills', weight: 40, score: 50, detail: 'You have 1 of the 2 skills named in the advert.' },
      { key: 'location', label: 'Location', weight: 10, score: null, detail: 'Missing.' }] },
  sponsorship_detail: { status: 'unclear', label: 'Sponsorship not mentioned', evidence: '', confidence: 'low', licence: 'licensed',
    licence_label: 'Employer found on the sponsor register', licence_names: 'ACME LIMITED', right_to_work: '', cautions: ['It does not mean it will for this role.'],
    sources: ['Advert text'], checked_at: '2026-12-02T09:00:00' },
}
const search = {
  id: 1, name: 'My search', terms: ['developer'], location: 'London', distance: 25, max_days: 7, max_years: 4, need_sponsorship: true,
  sources: ['greenhouse'], greenhouse_boards: [], lever_sites: [], board_titles: ['developer'], usable_sources: [] as string[],
}

let calls: { path: string; method: string; body: unknown }[]
let replies: Record<string, unknown>

beforeEach(() => {
  calls = []
  replies = { '/api/searches': [search], '/api/discovery/runs': [], '/api/approvals': [], '/api/agents': [], '/api/agents/executions': [], '/api/documents': [], [`/api/jobs/${encodeURIComponent(job.uid)}/cv-advice`]: ['Rust is asked for.'], '/api/ai/status': { provider: 'Ollama', model: 'llama3.1:8b', local: true, ready: true, detail: 'Ready' }, '/api/jobs': { items: [job], total: 1, page: 1, page_size: 20 }, [`/api/jobs/${encodeURIComponent(job.uid)}`]: detail }
  vi.stubGlobal('scrollTo', vi.fn())
  vi.stubGlobal('fetch', vi.fn(async (url: string, options: RequestInit = {}) => {
    calls.push({ path: url, method: options.method ?? 'GET', body: options.body ? JSON.parse(String(options.body)) : undefined })
    const reply = replies[url.split('?')[0]]
    return reply === undefined
      ? new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 })
      : new Response(JSON.stringify(reply), { status: 200 })
  }))
})

const open = (path: string) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={[path]}><App /></MemoryRouter>
  </QueryClientProvider>,
)

test('a search with nowhere to look explains what to do and cannot be started', async () => {
  open('/jobs')
  expect(await screen.findByText(/nowhere to look yet/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Search job boards' })).toBeDisabled()
})

test('typing in the search box filters the jobs', async () => {
  open('/jobs')
  await userEvent.type(await screen.findByLabelText('Search title, employer and advert'), 'python')
  await waitFor(() => expect(calls.some((call) => call.path.startsWith('/api/jobs?') && call.path.includes('q=python'))).toBe(true))
})

test('shortlisting a job sends it to applications', async () => {
  replies['/api/applications'] = {}
  open('/jobs')
  await userEvent.click(await screen.findByRole('button', { name: 'Shortlist' }))
  await waitFor(() => expect(calls).toContainEqual({ path: '/api/applications', method: 'POST', body: { job_uid: job.uid, stage: 'shortlisted' } }))
})

test('the job page explains the score and shows advert text as text', async () => {
  const { container } = open(`/jobs/${encodeURIComponent(job.uid)}`)
  expect(await screen.findByText('You have 1 of the 2 skills named in the advert.')).toBeInTheDocument()
  expect(screen.getByText('Not judged')).toBeInTheDocument()
  expect(screen.getByText('It does not mean it will for this role.')).toBeInTheDocument()
  expect(container.querySelector('img')).toBeNull()
})

test('required and optional skills are shown with their evidence', async () => {
  open(`/jobs/${encodeURIComponent(job.uid)}`)
  expect(await screen.findByRole('heading', { name: 'Asked for' })).toBeInTheDocument()
  expect(screen.getByText('(you have Python)')).toBeInTheDocument()
  expect(screen.getByText('Shown in: Shop API')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Nice to have' })).toBeInTheDocument()
})

test('an AI review is requested on demand and shows its quotes', async () => {
  const path = `/api/jobs/${encodeURIComponent(job.uid)}`
  replies[`${path}/analyse`] = detail
  open(`/jobs/${encodeURIComponent(job.uid)}`)
  await userEvent.click(await screen.findByRole('button', { name: 'Review with AI' }))
  await waitFor(() => expect(calls).toContainEqual({ path: `${path}/analyse`, method: 'POST', body: { again: false } }))
})

test('a stored AI review shows quotes, replaced sentences and that it is out of date', async () => {
  replies[`/api/jobs/${encodeURIComponent(job.uid)}`] = { ...detail, ai_review: {
    summary: 'A developer job.', strengths: [{ point: 'Python fits', advert_quote: 'Java or Python', profile_quote: 'API in Python' }], gaps: [], unchecked: ['Comfortable with change'], questions: [],
    replaced: 2, provider: 'Ollama', model: 'llama3.1:8b', created_at: '2026-12-02T09:00:00', outdated: true } }
  open(`/jobs/${encodeURIComponent(job.uid)}`)
  expect(await screen.findByText('Python fits')).toBeInTheDocument()
  expect(screen.getByText(/2 were replaced for claiming/)).toBeInTheDocument()
  expect(screen.getByText(/has changed since this was written/)).toBeInTheDocument()
})

test('without a model the page says what to do and offers no button', async () => {
  replies['/api/ai/status'] = { provider: 'Ollama', model: '', local: true, ready: false, detail: 'Ollama is not running' }
  open(`/jobs/${encodeURIComponent(job.uid)}`)
  expect(await screen.findByText('Ollama is not running')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Review/ })).toBeNull()
})

test('an error is shown with a way to try again', async () => {
  delete replies['/api/jobs']
  open('/jobs')
  expect(await screen.findByRole('alert')).toHaveTextContent('Not found')
  expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
})

test('tags are added with a comma or Enter, without repeats', async () => {
  const change = vi.fn()
  render(<TagInput id="skills" value={['Python']} onChange={change} />)
  await userEvent.type(screen.getByRole('textbox'), 'SQL,Python{Enter}')
  expect(change).toHaveBeenNthCalledWith(1, ['Python', 'SQL'])
  expect(change).toHaveBeenNthCalledWith(2, ['Python'])
})

const cv = {
  id: 7, kind: 'cv', title: 'CV for Graduate Developer', job_uid: job.uid, job_title: job.title, company: 'Acme', status: 'draft', file_name: null, file_size: null, written_by: 'rules',
  created_at: '2026-12-02T09:00:00', updated_at: '2026-12-02T09:00:00', text: '', notes: [], warnings: ['Skills: Rust is not in your profile'],
  content: { name: 'Sam', contact: [], summary: '', skills: ['Rust'], projects: [{ title: 'Shop API', subtitle: '', link: '', points: ['An API'], include: true }], employment: [], education: [], certifications: [], achievements: [] },
}

test('a draft shows its warnings, cannot be downloaded, and is approved on purpose', async () => {
  replies['/api/documents/7'] = cv
  replies['/api/documents/7/approve'] = { ...cv, status: 'approved' }
  open('/documents/7')
  expect(await screen.findByText('Skills: Rust is not in your profile')).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: /Word|PDF/ })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'It is all true, approve' }))
  await waitFor(() => expect(calls).toContainEqual({ path: '/api/documents/7/approve', method: 'POST', body: { accept_warnings: true } }))
})

test('edits must be saved before approval, without empty lines', async () => {
  replies['/api/documents/7'] = cv
  open('/documents/7')
  await userEvent.type(await screen.findByLabelText('Points'), '{Enter}{Enter}Used by staff')
  expect(screen.getByRole('button', { name: /approve/ })).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Save draft' }))
  await waitFor(() => expect(calls.find((call) => call.method === 'PUT')?.body).toMatchObject({ content: { projects: [{ points: ['An API', 'Used by staff'] }] } }))
})

test('a CV adds to the profile and never replaces what is there', () => {
  const empty = { email: '', phone: '', website: '', certifications: [], achievements: [], education: [], employment: [], projects: [] }
  const mine = { ...empty, name: 'Sam Lee', summary: '', skills: ['Python'], projects: [{ name: 'Shop API', description: 'Mine', skills: [], url: '' }] } as unknown as Profile
  const found = { ...empty, name: 'S. LEE', summary: 'From the CV', skills: ['python', 'SQL'], projects: [{ name: 'shop api', description: 'Other', skills: [], url: '' }, { name: 'Chess', description: '', skills: [], url: '' }] } as unknown as Profile
  const merged = addFromCV(mine, found)
  expect([merged.name, merged.summary, merged.skills]).toEqual(['Sam Lee', 'From the CV', ['Python', 'SQL']])
  expect(merged.projects.map((item) => item.description)).toEqual(['Mine', ''])
})

const question = { id: 5, run_id: 1, kind: 'shortlist', job_uid: job.uid, title: 'Shortlist Graduate Developer at Acme', reason: '72% match.', status: 'pending', created_at: '2026-12-02T09:00:00', decided_at: null }
const schedule = {
  id: 1, name: 'Morning search', workflow: 'daily', search_id: 1, repeat: 'weekdays', at: '08:00', every_hours: 6, enabled: false, last_run_at: null, next_run_at: null,
  options: { suggest: 5, min_score: 60, min_salary: null, ai_reviews: 3 },
}

test('an agent question can be answered, and drafting can be added to a yes', async () => {
  replies['/api/automation'] = { paused: false, schedules: [schedule] }
  replies['/api/approvals'] = [question]
  replies['/api/approvals/5'] = { ...question, status: 'approved' }
  open('/automation')
  await userEvent.click(await screen.findByRole('button', { name: 'Shortlist and draft documents' }))
  await waitFor(() => expect(calls).toContainEqual({ path: '/api/approvals/5', method: 'POST', body: { approve: true, prepare: true, use_ai: true } }))
})

test('automation can be paused, and a schedule switched on without losing its settings', async () => {
  replies['/api/automation'] = { paused: false, schedules: [schedule] }
  replies['/api/automation/schedules/1'] = schedule
  open('/automation')
  await userEvent.click(await screen.findByRole('switch', { name: 'Run Morning search on schedule' }))
  await waitFor(() => expect(calls.find((call) => call.path.endsWith('/schedules/1'))?.body).toMatchObject({ enabled: true, at: '08:00', search_id: 1, options: schedule.options }))
  await userEvent.click(screen.getByRole('button', { name: 'Pause automation' }))
  await waitFor(() => expect(calls).toContainEqual({ path: '/api/automation', method: 'PUT', body: { paused: true } }))
})

const reply = { id: 2, role: 'assistant', text: 'Move Graduate Developer at Acme to applied?', tool: 'update_stage', cards: [], written_by: 'rules', created_at: '2026-12-02T09:00:00',
  action: { kind: 'stage', label: 'Move to applied', status: 'offered', result: '', to: '' } }
const talk = { id: 3, title: 'mark this as applied', updated_at: '2026-12-02T09:00:00', focus: 'Graduate Developer at Acme', messages: [{ ...reply, id: 1, role: 'you', text: 'mark this as applied', action: null }, reply] }

test('the assistant offers an action, and only a click carries it out', async () => {
  replies['/api/assistant/conversations'] = []
  replies['/api/assistant/messages'] = talk
  replies['/api/assistant/conversations/3'] = talk
  replies['/api/assistant/messages/2/action'] = talk
  open(`/assistant?job=${encodeURIComponent(job.uid)}`)
  await userEvent.type(await screen.findByLabelText('Your question'), 'mark this as applied{Enter}')
  await waitFor(() => expect(calls).toContainEqual({ path: '/api/assistant/messages', method: 'POST', body: { text: 'mark this as applied', conversation_id: null, job_uid: job.uid } }))
  const button = await screen.findByRole('button', { name: 'Move to applied' })
  expect(calls.some((call) => call.path.endsWith('/action'))).toBe(false)
  await userEvent.click(button)
  await waitFor(() => expect(calls).toContainEqual({ path: '/api/assistant/messages/2/action', method: 'POST', body: { confirm: true } }))
})

test('practice shows feedback after an answer, and not before', async () => {
  const question = { id: 1, kind: 'technical', skill: 'Docker', text: 'What is a container?', outline: [], answer: '', feedback: null, written_by: '' }
  const session = { id: 4, title: 'Practice', job_uid: null, created_at: '2026-12-02T09:00:00', finished_at: null, result: { answered: 0, total: 1, average: null, by_kind: {}, practise: [] }, questions: [question] }
  replies['/api/interviews/4'] = session
  replies['/api/interviews/4/questions/1'] = session
  open('/interviews/4')
  expect(await screen.findByText(/Answer first/)).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Your answer'), 'A running image')
  await userEvent.click(screen.getByRole('button', { name: 'Get feedback' }))
  await waitFor(() => expect(calls).toContainEqual({ path: '/api/interviews/4/questions/1', method: 'POST', body: { answer: 'A running image', use_ai: false } }))
})
