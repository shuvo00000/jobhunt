import { Download, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { api, type Backup, type Diagnostics } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { useApi, useChange } from '@/lib/hooks'

export function Backups() {
  const { data } = useApi<Backup[]>('/backups')
  const make = useChange(() => api<Backup>('/backups', 'POST'), { done: 'Backup made' })
  return (
    <>
      <p className="text-muted-foreground">One is made each day while JobHunt runs, and the last seven are kept. A backup holds your jobs, applications, profile and files, so keep downloads private. Keys from .env are not in it.</p>
      <Button size="sm" disabled={make.isPending} onClick={() => make.mutate(undefined)}>{make.isPending ? 'Making a backup' : 'Back up now'}</Button>
      {data?.length ? <ul className="divide-y">{data.slice(0, 10).map((item) => <BackupRow key={item.name} item={item} />)}</ul> : <p className="text-muted-foreground">No backups yet.</p>}
      <p className="text-xs text-muted-foreground">To put one back, close JobHunt and run: <code className="break-all">.venv\Scripts\python -m backend.restore data\backups\NAME.zip</code></p>
    </>
  )
}

function BackupRow({ item }: { item: Backup }) {
  const [sure, setSure] = useState(false)
  const remove = useChange(() => api(`/backups/${item.name}`, 'DELETE'), { done: 'Backup deleted' })
  return (
    <li className="flex items-center gap-2 py-2">
      <span className="min-w-0 grow">{formatDateTime(item.at)}<span className="block text-xs text-muted-foreground">{item.name.includes('-daily-') ? 'Daily' : 'Made by you'} · {(item.size / 1_048_576).toFixed(1)} MB</span></span>
      <Button asChild size="icon-sm" variant="ghost"><a href={`/api/backups/${item.name}`} download aria-label={`Download the backup of ${formatDateTime(item.at)}`}><Download /></a></Button>
      <Button size={sure ? 'sm' : 'icon-sm'} variant={sure ? 'destructive' : 'ghost'} disabled={remove.isPending} aria-label={`Delete the backup of ${formatDateTime(item.at)}`} onBlur={() => setSure(false)} onClick={() => (sure ? remove.mutate(undefined) : setSure(true))}><Trash2 />{sure && 'Delete'}</Button>
    </li>
  )
}

export function Problems() {
  const { data } = useApi<Diagnostics>('/diagnostics')
  const clear = useChange(() => api('/diagnostics/errors', 'DELETE'), { done: 'List cleared' })
  if (!data) return null
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(data, null, 2))
      toast.success('Copied')
    } catch {
      toast.error('The browser did not allow copying')
    }
  }
  return (
    <>
      <p className="text-muted-foreground">Version {data.version}, Python {data.python}, {data.system}. {data.jobs.toLocaleString('en-GB')} jobs in {data.database_mb} MB.</p>
      {data.errors.length ? (
        <ul className="max-h-80 divide-y overflow-y-auto" tabIndex={0} aria-label="Problems">{data.errors.slice(0, 30).map((item, index) => (
          <li key={index} className="py-2"><p className="break-words">{item.message}</p><p className="text-xs text-muted-foreground">{formatDateTime(item.at)} · {item.where}{item.count > 1 && ` · ${item.count} times`}</p>
            {item.detail && <details className="text-xs"><summary className="cursor-pointer text-muted-foreground">Details</summary><pre className="mt-1 max-h-48 overflow-auto rounded bg-muted p-2" tabIndex={0}>{item.detail}</pre></details>}</li>))}</ul>
      ) : <p>No problems have been recorded.</p>}
      <div className="flex gap-2"><Button size="sm" variant="outline" onClick={() => void copy()}>Copy for a bug report</Button>{data.errors.length > 0 && <Button size="sm" variant="ghost" disabled={clear.isPending} onClick={() => clear.mutate(undefined)}>Clear</Button>}</div>
      <p className="text-xs text-muted-foreground">Problems are stored on this computer only. Keys and email addresses are removed.</p>
    </>
  )
}
