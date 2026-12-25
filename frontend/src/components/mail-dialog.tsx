import { useState } from 'react'
import { Choice, Field } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Textarea } from '@/components/ui/textarea'
import { api, applicationPath, type MailReading } from '@/lib/api'
import { capitalise, formatDateTime } from '@/lib/format'
import { useChange } from '@/lib/hooks'

/** Paste an email, see what it means, and update the application if you agree. */
export function MailDialog({ onClose }: { onClose: () => void }) {
  const [text, setText] = useState('')
  const [found, setFound] = useState<MailReading>()
  const [uid, setUid] = useState('')
  const read = useChange(() => api<MailReading>('/mail/read', 'POST', { text }), { onSuccess: (result) => { setFound(result); setUid(result.matches[0]?.uid ?? '') } })
  const update = useChange(() => {
    const date = found!.date
    // An interview time belongs in the interview field, and a test has a deadline.
    const when = !date ? {} : found!.stage === 'interview' ? { interview_at: date.length === 10 ? `${date}T09:00` : date } : { deadline: date.slice(0, 10) }
    return api(applicationPath(uid), 'PATCH', { stage: found!.stage, ...when })
  }, { done: 'Application updated', onSuccess: onClose })
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90svh] overflow-y-auto sm:max-w-lg">
        <DialogHeader><DialogTitle>Read an email</DialogTitle><DialogDescription>Paste an email from an employer. It is read on this computer and not stored.</DialogDescription></DialogHeader>
        <form className="space-y-4" onSubmit={(event) => { event.preventDefault(); read.mutate(undefined) }}>
          <Field label="Email, with its subject if you can" htmlFor="mail"><Textarea id="mail" className="max-h-60 min-h-36" required minLength={10} maxLength={50000} value={text} onChange={(event) => { setText(event.target.value); setFound(undefined) }} /></Field>
          <Button type="submit" variant={found ? 'outline' : 'default'} disabled={read.isPending}>Read it</Button>
        </form>
        {found && (
          <div role="status" className="space-y-3 rounded-lg border p-4 text-sm">
            <p className="font-medium">{found.label}</p>
            {found.evidence && <blockquote className="border-l-2 border-primary pl-3 italic">{found.evidence}</blockquote>}
            {found.date && <p>Date found: {formatDateTime(found.date)}{found.date.length === 10 && found.stage === 'interview' && ', with no time. It is saved as 9:00, so correct it afterwards.'}</p>}
            {found.note && <p className="text-muted-foreground">{found.note}</p>}
            {found.kind && !found.matches.length && <p className="text-muted-foreground">I could not tell which application this is about. Update it on the board yourself.</p>}
            {found.stage && found.matches.length > 0 && (
              <>
                <Field label="Application"><Choice label="Application" value={uid} onChange={setUid} options={found.matches.map((item) => [item.uid, `${item.title} at ${item.company} (${item.stage})`])} /></Field>
                <Button disabled={!uid || update.isPending} onClick={() => update.mutate(undefined)}>Move to {capitalise(found.stage)}</Button>
              </>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
