import { CircleAlert, CircleCheck, CircleX, LoaderCircle } from 'lucide-react'
import type { Run } from '@/lib/api'
import { formatDateTime } from '@/lib/format'

const ICONS = {
  running: <LoaderCircle className="size-4 animate-spin text-primary" aria-hidden />,
  succeeded: <CircleCheck className="size-4 text-emerald-600 dark:text-emerald-400" aria-hidden />,
  partial: <CircleAlert className="size-4 text-amber-600 dark:text-amber-400" aria-hidden />,
  failed: <CircleX className="size-4 text-destructive" aria-hidden />,
}
const WORDS = { running: 'Searching now', succeeded: 'Finished', partial: 'Finished with problems', failed: 'Failed' }

export function RunStatus({ run }: { run: Run }) {
  return (
    <div className="flex gap-3 text-sm" aria-live="polite">
      <span className="mt-0.5">{ICONS[run.status]}</span>
      <div className="min-w-0">
        <p><span className="font-medium">{run.search_name}</span>: {WORDS[run.status]} <span className="text-muted-foreground">· {formatDateTime(run.started_at)}</span></p>
        <p className="text-muted-foreground">
          {run.status === 'running'
            ? 'This can take a few minutes, longer the first time while the sponsor register downloads.'
            : `${run.found} found, ${run.added} new, ${run.hidden} hidden by filters, ${run.updated} updated, ${run.repeated} repeated on another board`}
        </p>
        {run.problems.length > 0 && <ul className="mt-1 list-disc pl-4 text-muted-foreground">{run.problems.map((text) => <li key={text}>{text}</li>)}</ul>}
      </div>
    </div>
  )
}
