import { useState } from 'react'
import { Choice, Field } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { api, type AIStatus, type Schedule, type Search } from '@/lib/api'
import { useApi, useChange } from '@/lib/hooks'

export function ScheduleDialog({ schedule, isNew, onClose }: { schedule: Schedule; isNew: boolean; onClose: () => void }) {
  const [form, setForm] = useState(schedule)
  const [sure, setSure] = useState(false)
  const { data: searches } = useApi<Search[]>('/searches')
  const { data: ai } = useApi<AIStatus>('/ai/status')
  const set = (changes: Partial<Schedule>) => setForm((current) => ({ ...current, ...changes }))
  const option = (changes: Partial<Schedule['options']>) => set({ options: { ...form.options, ...changes } })
  const save = useChange(() => {
    const { name, workflow, search_id, repeat, at, every_hours, options, enabled } = form
    return api(isNew ? '/automation/schedules' : `/automation/schedules/${schedule.id}`, isNew ? 'POST' : 'PUT', { name, workflow, search_id, repeat, at, every_hours, options, enabled })
  }, { done: 'Schedule saved', onSuccess: onClose })
  const remove = useChange(() => api(`/automation/schedules/${schedule.id}`, 'DELETE'), { done: 'Schedule deleted', onSuccess: onClose })
  const number = (id: string, label: string, value: number | null, min: number, max: number, change: (value: number | null) => void, hint?: string, optional = false) => (
    <Field label={label} htmlFor={id} hint={hint}>
      <Input id={id} type="number" min={min} max={max} required={!optional} value={value ?? ''} onChange={(event) => change(event.target.value === '' ? null : event.target.valueAsNumber)} />
    </Field>
  )
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90svh] overflow-y-auto sm:max-w-lg">
        <DialogHeader><DialogTitle>{isNew ? 'New schedule' : 'Edit schedule'}</DialogTitle><DialogDescription>It runs while JobHunt is running on this computer. No browser needs to be open.</DialogDescription></DialogHeader>
        <form className="space-y-5" onSubmit={(event) => { event.preventDefault(); save.mutate(undefined) }}>
          <Field label="Name" htmlFor="schedule-name"><Input id="schedule-name" required maxLength={200} value={form.name} onChange={(event) => set({ name: event.target.value })} /></Field>
          <Field label="What to do"><Choice label="What to do" value={form.workflow} onChange={(workflow) => set({ workflow: workflow as Schedule['workflow'] })}
            options={[['daily', 'Search, check and suggest jobs'], ['follow_ups', 'Only check my applications'], ['strategy', 'Review my week and set priorities']]} /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="How often"><Choice label="How often" value={form.repeat} onChange={(repeat) => set({ repeat: repeat as Schedule['repeat'] })}
              options={[['daily', 'Every day'], ['weekdays', 'Monday to Friday'], ['weekly', 'Every Monday'], ['hours', 'Every few hours']]} /></Field>
            {form.repeat === 'hours' ? number('every', 'Hours between runs', form.every_hours, 1, 168, (value) => set({ every_hours: value ?? 1 }))
              : <Field label="Time" htmlFor="at"><Input id="at" type="time" required value={form.at} onChange={(event) => set({ at: event.target.value })} /></Field>}
          </div>
          {form.workflow === 'daily' && (
            <>
              <Field label="Saved search" hint="Keywords, places, sources and sponsorship are set in the search itself, on the Discover page.">
                <Choice label="Saved search" value={String(form.search_id ?? '')} any={form.search_id ? undefined : 'Choose a search'} onChange={(id) => set({ search_id: Number(id) || null })} options={(searches ?? []).map((item) => [String(item.id), item.name])} />
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                {number('suggest', 'Most suggestions per run', form.options.suggest, 0, 20, (value) => option({ suggest: value ?? 0 }))}
                {number('min-score', 'Lowest match to suggest (%)', form.options.min_score, 0, 100, (value) => option({ min_score: value ?? 0 }))}
                {number('min-salary', 'Lowest salary (£)', form.options.min_salary, 0, 1_000_000, (min_salary) => option({ min_salary }), 'Jobs that state no salary are still suggested.', true)}
                {number('reviews', 'AI reviews per run', form.options.ai_reviews, 0, 10, (value) => option({ ai_reviews: value ?? 0 }),
                  !ai?.ready ? 'Skipped while no model is available.' : ai.local ? 'About a minute each, on this computer.' : `Each one is a paid request to ${ai.provider}.`)}
              </div>
            </>
          )}
          <div className="flex flex-wrap justify-between gap-2">
            {isNew ? <span /> : <Button type="button" variant="destructive" disabled={remove.isPending} onClick={() => (sure ? remove.mutate(undefined) : setSure(true))}>{sure ? 'Confirm delete' : 'Delete'}</Button>}
            <div className="flex gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" disabled={save.isPending}>Save schedule</Button></div>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}
