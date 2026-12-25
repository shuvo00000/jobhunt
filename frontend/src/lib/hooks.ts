import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { toast } from 'sonner'
import { api, applicationPath, jobPath, type AgentRun, type AgentRunDetail, type Application, type ApplicationDetail, type Approval, type Run, type Stage } from './api'

export function useApi<T>(path: string, options: { enabled?: boolean; keep?: boolean } = {}) {
  return useQuery({
    queryKey: [path],
    queryFn: () => api<T>(path),
    enabled: options.enabled,
    placeholderData: options.keep ? keepPreviousData : undefined,
  })
}

/** Send a change, say what happened, and refresh whatever is on screen. */
export function useChange<Input, Result = unknown>(
  send: (input: Input) => Promise<Result>,
  { done, onSuccess }: { done?: string; onSuccess?: (result: Result) => void } = {},
) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: send,
    onSuccess: async (result) => {
      if (done) toast.success(done)
      onSuccess?.(result)
      await client.invalidateQueries()
    },
    onError: (error) => toast.error(error.message),
  })
}

export const useSave = () =>
  useChange((job: { uid: string; saved: boolean }) => api(`${jobPath(job.uid)}/save`, 'POST', { saved: !job.saved }))

export const useHide = () =>
  useChange((input: { uid: string; hidden: boolean }) => api(`${jobPath(input.uid)}/hide`, 'POST', { hidden: input.hidden }))

export const useTrack = () =>
  useChange((input: { uid: string; stage: Stage }) => api<ApplicationDetail>('/applications', 'POST', { job_uid: input.uid, stage: input.stage }), {
    done: 'Added to your applications',
  })

export function useMove() {
  const client = useQueryClient()
  const change = useChange((input: { uid: string; stage: Stage | 'discovered' }) =>
    api(applicationPath(input.uid), 'PATCH', { stage: input.stage }))
  return (uid: string, stage: Stage | 'discovered') => {
    // Move the card straight away. The refresh afterwards corrects it if the server refused.
    client.setQueriesData<Application[]>(
      { predicate: (query) => String(query.queryKey[0]).startsWith('/applications?') },
      (items) => items?.map((item) => (item.uid === uid && stage !== 'discovered' ? { ...item, stage } : item)),
    )
    change.mutate({ uid, stage }, { onError: () => void client.invalidateQueries() })
  }
}

const BUSY = ['queued', 'running', 'cancelling']

/** The agents' latest runs. Looks often while something is happening, and refreshes the page when it ends. */
export function useAgentRuns(limit: number) {
  const client = useQueryClient()
  const { data } = useQuery({
    queryKey: ['agent-runs', limit],
    queryFn: () => api<AgentRun[]>(`/agents/executions?limit=${limit}`),
    refetchInterval: (query) => (query.state.data?.some((run) => BUSY.includes(run.status)) ? 2000 : 30_000),
  })
  const busy = data?.filter((run) => BUSY.includes(run.status)).length
  const before = useRef(0)
  useEffect(() => {
    if (busy === undefined) return
    if (busy < before.current) void client.invalidateQueries({ predicate: (query) => query.queryKey[0] !== 'agent-runs' })
    before.current = busy
  }, [busy, client])
  return data
}

export const useRunDetail = (id: number) => useQuery({
  queryKey: ['agent-run', id],
  queryFn: () => api<AgentRunDetail>(`/agents/executions/${id}`),
  refetchInterval: (query) => (query.state.data && BUSY.includes(query.state.data.status) ? 2000 : false),
})

/** How many questions wait for an answer. Scheduled runs can add some while the page is open. */
export const usePendingCount = () => useQuery({ queryKey: ['/approvals'], queryFn: () => api<Approval[]>('/approvals'), refetchInterval: 60_000 }).data?.length ?? 0

/** The most recent search run. Polls while it is going, then refreshes the page's data. */
export function useLatestRun() {
  const client = useQueryClient()
  const query = useQuery({
    queryKey: ['latest-run'],
    queryFn: async () => (await api<Run[]>('/discovery/runs?limit=1'))[0] ?? null,
    refetchInterval: (current) => (current.state.data?.status === 'running' ? 1500 : false),
  })
  const run = query.data
  const wasRunning = useRef(false)
  useEffect(() => {
    if (run?.status === 'running') wasRunning.current = true
    else if (run && wasRunning.current) {
      wasRunning.current = false
      if (run.status === 'failed') toast.error(run.problems[0] ?? 'The search failed')
      else toast.success(`Search finished: ${run.added} new ${run.added === 1 ? 'job' : 'jobs'}`)
      void client.invalidateQueries({ predicate: (item) => item.queryKey[0] !== 'latest-run' })
    }
  }, [run, client])
  return run
}
