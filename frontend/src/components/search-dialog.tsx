import { useState, type FormEvent } from 'react'
import { Field, TagInput } from '@/components/common'
import { CompanyPicker, withCompany } from '@/components/company-picker'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import { api, type Search, type Settings } from '@/lib/api'
import { sourceName } from '@/lib/format'
import { useApi, useChange } from '@/lib/hooks'

export function SearchDialog({ search, isNew, canDelete, onClose, onSaved }: {
  search: Search; isNew: boolean; canDelete: boolean; onClose: () => void; onSaved: (search: Search) => void
}) {
  const [form, setForm] = useState(search)
  const [confirming, setConfirming] = useState(false)
  const { data: settings } = useApi<Settings>('/settings')
  const set = (changes: Partial<Search>) => setForm((current) => ({ ...current, ...changes }))
  const save = useChange((body: Search) => api<Search>(isNew ? '/searches' : `/searches/${search.id}`, isNew ? 'POST' : 'PUT', body), {
    done: 'Search saved', onSuccess: (saved) => { onSaved(saved); onClose() },
  })
  const remove = useChange(() => api(`/searches/${search.id}`, 'DELETE'), { done: 'Search deleted', onSuccess: onClose })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate(form)
  }
  const number = (name: 'distance' | 'max_days' | 'max_years', label: string, min: number, max: number) => (
    <Field label={label} htmlFor={name}>
      <Input id={name} type="number" required min={min} max={max} value={Number.isNaN(form[name]) ? '' : form[name]} onChange={(event) => set({ [name]: event.target.valueAsNumber })} />
    </Field>
  )
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90svh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{isNew ? 'New search' : 'Edit search'}</DialogTitle>
          <DialogDescription>Company boards need no key. Adzuna and Reed need free keys in the .env file.</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-5">
          <Field label="Name" htmlFor="name"><Input id="name" required maxLength={200} value={form.name} onChange={(event) => set({ name: event.target.value })} /></Field>
          <fieldset className="space-y-2">
            <legend className="mb-1.5 text-sm font-medium">Sources</legend>
            {settings?.sources.map((source) => (
              <label key={source.name} className="flex items-center justify-between gap-3 rounded-lg border px-3 py-2 text-sm">
                <span>{sourceName(source.name)}{!source.ready && <span className="block text-xs text-muted-foreground">Needs {source.needs.join(' and ')} in .env</span>}</span>
                <Switch checked={form.sources.includes(source.name)} aria-label={sourceName(source.name)}
                  onCheckedChange={(on) => set({ sources: on ? [...form.sources, source.name] : form.sources.filter((name) => name !== source.name) })} />
              </label>
            ))}
          </fieldset>
          <section className="space-y-1.5"><h3 className="text-sm font-medium">Companies that need no key</h3><CompanyPicker search={form} toggle={(company) => setForm((current) => withCompany(current, company))} /></section>
          <Field label="Greenhouse boards" htmlFor="greenhouse" hint="The name in the address: job-boards.greenhouse.io/NAME">
            <TagInput id="greenhouse" value={form.greenhouse_boards} onChange={(greenhouse_boards) => set({ greenhouse_boards })} placeholder="For example monzo" />
          </Field>
          <Field label="Lever boards" htmlFor="lever" hint="The name in the address: jobs.lever.co/NAME">
            <TagInput id="lever" value={form.lever_sites} onChange={(lever_sites) => set({ lever_sites })} placeholder="For example palantir" />
          </Field>
          <Field label="Search terms" htmlFor="terms" hint="Used by Adzuna and Reed. Press Enter after each one.">
            <TagInput id="terms" value={form.terms} onChange={(terms) => set({ terms })} />
          </Field>
          <Field label="Title words to keep from company boards" htmlFor="titles" hint="A company board lists every role, so only titles with one of these words are kept.">
            <TagInput id="titles" value={form.board_titles} onChange={(board_titles) => set({ board_titles })} />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Location" htmlFor="location"><Input id="location" required value={form.location} onChange={(event) => set({ location: event.target.value })} /></Field>
            {number('distance', 'Within (miles)', 0, 500)}
            {number('max_days', 'Posted in the last (days)', 1, 365)}
            {number('max_years', 'Hide above (years of experience)', 0, 50)}
          </div>
          <label className="flex items-center justify-between gap-3 text-sm">
            <span>I need visa sponsorship<span className="block text-xs text-muted-foreground">Hides adverts that clearly refuse it. Unclear ones stay visible.</span></span>
            <Switch checked={form.need_sponsorship} aria-label="I need visa sponsorship" onCheckedChange={(need_sponsorship) => set({ need_sponsorship })} />
          </label>
          <div className="flex flex-wrap justify-between gap-2">
            {!isNew && canDelete
              ? <Button type="button" variant="destructive" disabled={remove.isPending} onClick={() => (confirming ? remove.mutate(undefined) : setConfirming(true))}>{confirming ? 'Confirm delete' : 'Delete'}</Button>
              : <span />}
            <div className="flex gap-2">
              <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
              <Button type="submit" disabled={save.isPending}>Save search</Button>
            </div>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}
