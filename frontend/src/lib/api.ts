export const STAGES = ['shortlisted', 'preparing', 'applied', 'assessment', 'interview', 'offer', 'rejected', 'withdrawn'] as const
export type Stage = (typeof STAGES)[number]

export interface MatchSummary { score: number | null; coverage: number; why: string }
export interface Job {
  uid: string; source: string; title: string; company: string; location: string; url: string; posted: string; closes: string
  salary: string; status: string; saved: boolean; first_seen: string; level: string; work_mode: string; employment_type: string
  sponsorship: string; licence: string; full_text: boolean; hidden_reason: string; match: MatchSummary | null
}
export interface JobPage { items: Job[]; total: number; page: number; page_size: number }
export interface MatchPart { key: string; label: string; weight: number; score: number | null; detail: string }
export interface Match extends MatchSummary {
  blockers: string[]; parts: MatchPart[]; skills: SkillJudgement[]; separated: boolean; partial_text: boolean
}
export interface SkillJudgement {
  skills: string[]; matched: string[]; level: 'required' | 'optional' | 'mentioned'; status: 'have' | 'related' | 'missing'
  evidence: string[]; sentence: string
}
export interface AIReview {
  summary: string; strengths: { point: string; advert_quote: string; profile_quote: string }[]
  gaps: { point: string; advert_quote: string; advice: string }[]; unchecked: string[]; questions: string[]; replaced: number
  provider: string; model: string; created_at: string; outdated: boolean
}
export interface AIStatus { provider: string; model: string; local: boolean; ready: boolean; detail: string }
export interface SkillGaps {
  considered: number; gaps: { skill: string; required: number; other: number; reason: string; jobs: { uid: string; title: string; company: string }[] }[]
  strengths: { skill: string; jobs: number; shown: boolean }[]
}
export interface Sponsorship {
  status: string; label: string; evidence: string; confidence: string; licence: string; licence_label: string
  licence_names: string; right_to_work: string; cautions: string[]; sources: string[]; checked_at: string
}
export interface JobDetail extends Omit<Job, 'match'> {
  description: string; last_seen_at: string | null; match: Match | null; sponsorship_detail: Sponsorship
  ai_score: number | null; ai_verdict: string; ai_review: AIReview | null
  asks: { duties: string[]; soft_skills: string[]; education: string; graduation: string }
}
export interface Application extends Job {
  stage: Stage; applied_on: string | null; deadline: string | null; interview_at: string | null
  next_follow_up: string | null; moved_at: string
}
export interface FollowUp { id: number; due_on: string; note: string; done_at: string | null }
export interface ApplicationDetail extends Application {
  contact_name: string; contact_email: string; notes: string; description: string
  follow_ups: FollowUp[]; timeline: { at: string; kind: string; text: string }[]
}
export interface Search {
  id: number; name: string; terms: string[]; location: string; distance: number; max_days: number; max_years: number
  need_sponsorship: boolean; sources: string[]; greenhouse_boards: string[]; lever_sites: string[]; board_titles: string[]
  usable_sources: string[]
}
export interface Run {
  id: number; search_id: number | null; search_name: string; status: 'running' | 'succeeded' | 'partial' | 'failed'
  started_at: string; finished_at: string | null; found: number; added: number; hidden: number; updated: number
  repeated: number; problems: string[]
}
export type EducationLevel = 'school' | 'foundation' | 'bachelor' | 'master' | 'doctorate' | 'other'
export interface Education { institution: string; level: EducationLevel; subject: string; grade: string; end_year: number | null; details: string }
export interface Employment { employer: string; title: string; dates: string; description: string; skills: string[] }
export interface Project { name: string; description: string; skills: string[]; url: string }
export interface Profile {
  name: string; email: string; phone: string; website: string; summary: string; work_authorisation: string; salary_min: number | null
  certifications: string[]; achievements: string[]; education: Education[]; employment: Employment[]; projects: Project[]
  skills: string[]; target_titles: string[]; locations: string[]; years_experience: number | null
  needs_sponsorship: boolean; updated_at?: string | null
}
export interface DocumentSummary {
  id: number; kind: 'upload' | 'cv' | 'letter'; title: string; job_uid: string | null; job_title: string; company: string
  status: 'original' | 'draft' | 'approved'; file_name: string | null; file_size: number | null; written_by: string; created_at: string; updated_at: string
}
export interface CVEntry { title: string; subtitle: string; link: string; points: string[]; include: boolean }
export interface CVContent {
  name: string; contact: string[]; summary: string; skills: string[]; projects: CVEntry[]; employment: CVEntry[]; education: CVEntry[]
  certifications: string[]; achievements: string[]
}
export interface LetterContent { name: string; contact: string[]; date: string; employer: string; greeting: string; body: string; closing: string }
export interface DocumentDetail extends DocumentSummary { content: CVContent | LetterContent | null; text: string; notes: string[]; warnings: string[] }
export interface AgentRun {
  id: number; workflow: string; title: string; trigger: 'manual' | 'schedule' | 'approval'; job_uid: string | null
  status: 'queued' | 'running' | 'cancelling' | 'waiting' | 'succeeded' | 'partial' | 'failed' | 'cancelled'
  summary: string; created_at: string; started_at: string | null; finished_at: string | null
}
export interface AgentRunDetail extends AgentRun {
  steps: { id: number; name: string; agent: string; status: string; attempts: number; error: string; log: { at: string; text: string }[]; started_at: string; finished_at: string | null }[]
  problems: string[]; documents: number[]; practice_id: number | null
}
export interface Advice { title: string; reason: string; link: string }
export interface PracticeResult { answered: number; total: number; average: number | null; by_kind: Record<string, number>; practise: string[] }
export interface PracticeSummary { id: number; title: string; job_uid: string | null; created_at: string; finished_at: string | null; result: PracticeResult }
export interface PracticeQuestion {
  id: number; kind: 'technical' | 'behavioural' | 'project'; skill: string; text: string; outline: string[]; answer: string; written_by: string
  feedback: { score: number | null; good: string[]; missing: string[]; tips: string[]; comment: string; comment_by: string; follow_up: string } | null
}
export interface PracticeDetail extends PracticeSummary { questions: PracticeQuestion[] }
export interface InterviewGuide {
  topics: { skill: string; status: 'have' | 'related' | 'missing'; sentence: string; practice: string[] }[]; projects: { name: string; skills: string[] }[]; ask_them: string[]
}
export interface Analytics {
  applications: number; replies: number; interviews: number; offers: number; waiting: number; reply_days: number | null; last_two_weeks: number
  groups: { title: string; rows: { name: string; applications: number; interviews: number; enough: boolean }[] }[]
  weekly: { week: string; applications: number }[]; practice: PracticeResult; advice: Advice[]; priorities: Advice[]
}
export interface MailReading {
  kind: string; label: string; evidence: string; matches: { uid: string; title: string; company: string; stage: string }[]; stage: Stage | null; date: string | null; note: string
}
export type ChatCard =
  | { type: 'jobs'; jobs: { uid: string; title: string; company: string; location: string; score: number | null; why: string; status: string; sponsorship: string; licence: string }[] }
  | { type: 'list'; title: string; items: { text: string; to?: string }[] } | { type: 'link'; label: string; to: string } | { type: 'suggestions'; items: string[] }
export interface ChatMessage {
  id: number; role: 'you' | 'assistant'; text: string; tool: string; cards: ChatCard[]; written_by: string; created_at: string
  action: { kind: string; label: string; status: 'offered' | 'done' | 'declined' | 'failed'; result: string; to: string } | null
}
export interface Conversation { id: number; title: string; updated_at: string }
export interface ConversationDetail extends Conversation { messages: ChatMessage[]; focus: string }
export interface Setup { steps: { key: string; title: string; text: string; link: string; done: boolean; optional: boolean }[]; finished: boolean; hidden: boolean }
export interface CompanyBoard { name: string; source: 'greenhouse' | 'lever'; board: string; about: string }
export interface Backup { name: string; size: number; at: string }
export interface Diagnostics { version: string; python: string; system: string; database_mb: number; jobs: number; errors: { at: string; where: string; message: string; detail: string; count: number }[] }
export interface AgentInfo { name: string; title: string; responsibility: string; asks_first: string; tools: string[] }
export interface Approval {
  id: number; run_id: number; kind: 'shortlist' | 'follow_up' | 'interview' | 'continue'; job_uid: string | null; title: string; reason: string
  status: 'pending' | 'approved' | 'rejected' | 'expired'; created_at: string; decided_at: string | null
}
export interface Schedule {
  id: number; name: string; workflow: 'daily' | 'follow_ups' | 'strategy'; search_id: number | null; repeat: 'daily' | 'weekdays' | 'weekly' | 'hours'; at: string; every_hours: number
  options: { suggest: number; min_score: number; min_salary: number | null; ai_reviews: number }; enabled: boolean; last_run_at: string | null; next_run_at: string | null
}
export interface Automation { paused: boolean; schedules: Schedule[] }
export interface DatedItem { uid: string; title: string; company: string; kind: string; date: string; text: string }
export interface Dashboard {
  metrics: Record<string, number>; pipeline: { stage: Stage; count: number }[]; activity: { week: string; applications: number }[]
  upcoming: DatedItem[]; attention: DatedItem[]; recent: Job[]; recommended: Job[]; runs: Run[]; agent_runs: AgentRun[]; approvals: number; summary: string; has_profile: boolean
}
export interface Settings {
  sources: { name: string; ready: boolean; needs: string[] }[]; register_downloaded_at: string | null
  register_employers: number | null; follow_up_days: number; database: string
}
export interface EmployerCheck { company: string; licence: string; label: string; names: string; problem: string }

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

export function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  return request<T>(path, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}

export function uploadFile(file: File, jobUid = ''): Promise<DocumentDetail> {
  const body = new FormData()
  body.set('file', file)
  body.set('job_uid', jobUid)
  return request('/documents/upload', { method: 'POST', body })
}

async function request<T>(path: string, options: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, options)
  } catch {
    throw new ApiError('JobHunt is not responding. Check that the backend is running.', 0)
  }
  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(explain(data, response.status), response.status)
  return data as T
}

/** FastAPI sends a string for our own errors and a list for validation errors. */
function explain(data: unknown, status: number): string {
  const detail = (data as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail[0]) {
    const { loc, msg } = detail[0] as { loc: (string | number)[]; msg: string }
    const field = loc.filter((part) => typeof part === 'string' && part !== 'body').join(' ').replaceAll('_', ' ')
    return `${field}: ${msg.replace('Value error, ', '')}`
  }
  if (status >= 502 && status <= 504) return 'JobHunt is not responding. Check that the backend is running.'
  return `Something went wrong (error ${status}).`
}

/** Remember an error of the interface, so that Settings can show it. It must never cause another one. */
export function reportError(error: unknown) {
  const { message, stack } = error instanceof Error ? error : new Error(String(error))
  void fetch('/api/diagnostics/errors', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ where: location.pathname.slice(0, 200), message: (message || 'Unknown').slice(0, 1000), detail: (stack ?? '').slice(0, 8000) }),
  }).catch(() => undefined)
}

export const jobPath = (uid: string) => `/jobs/${encodeURIComponent(uid)}`
export const applicationPath = (uid: string) => `/applications/${encodeURIComponent(uid)}`
