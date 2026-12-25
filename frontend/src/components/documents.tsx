import { Bot, FileText, LoaderCircle, Lightbulb, Paperclip, Sparkles } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Pill } from '@/components/badges'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Switch } from '@/components/ui/switch'
import { api, jobPath, uploadFile, type AIStatus, type DocumentDetail, type DocumentSummary } from '@/lib/api'
import { formatDate } from '@/lib/format'
import { useApi, useChange } from '@/lib/hooks'

const KINDS = { upload: 'File', cv: 'CV', letter: 'Cover letter' }

export function DocumentRow({ item, showJob }: { item: DocumentSummary; showJob?: boolean }) {
  return (
    <li className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
      <FileText className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
      <div className="min-w-0 grow">
        <Link to={`/documents/${item.id}`} className="font-medium break-words hover:text-primary hover:underline">{item.title}</Link>
        <p className="text-xs text-muted-foreground">
          {[KINDS[item.kind], showJob && item.company, item.kind !== 'upload' && (item.written_by === 'rules' ? 'from your own words' : `worded with ${item.written_by}`), formatDate(item.updated_at)].filter(Boolean).join(' · ')}
        </p>
      </div>
      {item.status !== 'original' && <Pill tone={item.status === 'approved' ? 'good' : 'warn'}>{item.status === 'approved' ? 'Approved' : 'Draft'}</Pill>}
    </li>
  )
}

export function UploadButton({ jobUid, label, onDone, variant = 'outline' }: { jobUid?: string; label: string; onDone?: (item: DocumentDetail) => void; variant?: 'outline' | 'default' }) {
  const input = useRef<HTMLInputElement>(null)
  const upload = useChange((file: File) => uploadFile(file, jobUid), { done: 'File stored on this computer', onSuccess: onDone })
  return (
    <>
      <input ref={input} type="file" accept=".pdf,.docx" hidden
        onChange={(event) => {
          const file = event.target.files?.[0]
          if (file) upload.mutate(file)
          event.target.value = ''
        }} />
      <Button variant={variant} disabled={upload.isPending} onClick={() => input.current?.click()}>
        {upload.isPending ? <LoaderCircle className="animate-spin" /> : <Paperclip />} {label}
      </Button>
    </>
  )
}

/** Drafts, attachments and advice for one job. */
export function JobDocuments({ uid, canWrite, attach }: { uid: string; canWrite: boolean; attach?: boolean }) {
  const navigate = useNavigate()
  const { data: items } = useApi<DocumentSummary[]>(`/documents?${new URLSearchParams({ job_uid: uid })}`)
  const { data: tips } = useApi<string[]>(`${jobPath(uid)}/cv-advice`)
  const { data: ai } = useApi<AIStatus>('/ai/status')
  const [wantsAI, setWantsAI] = useState(true)
  const useAI = wantsAI && !!ai?.ready
  const write = useChange((kind: 'cv' | 'letter') => api<DocumentDetail>(`${jobPath(uid)}/documents`, 'POST', { kind, use_ai: useAI }), {
    done: 'Draft ready. Check every line before you approve it.', onSuccess: (item) => navigate(`/documents/${item.id}`),
  })
  const prepare = useChange(() => api(`${jobPath(uid)}/prepare`, 'POST', { use_ai: useAI }), { done: 'The agents are working on it. Follow it in the Automation Centre.' })
  return (
    <Card>
      <CardHeader><CardTitle><h2>CV and documents</h2></CardTitle></CardHeader>
      <CardContent className="space-y-4">
        {!!items?.length && <ul className="divide-y">{items.map((item) => <DocumentRow key={item.id} item={item} />)}</ul>}
        {canWrite ? (
          <>
            <div className="flex flex-wrap gap-2">
              <Button disabled={write.isPending} onClick={() => write.mutate('cv')}>{write.isPending && write.variables === 'cv' ? <LoaderCircle className="animate-spin" /> : <Sparkles />} Draft a CV</Button>
              <Button variant="secondary" disabled={write.isPending} onClick={() => write.mutate('letter')}>{write.isPending && write.variables === 'letter' ? <LoaderCircle className="animate-spin" /> : <Sparkles />} Draft a cover letter</Button>
              <Button variant="outline" disabled={prepare.isPending || write.isPending} onClick={() => prepare.mutate(undefined)}><Bot /> Prepare both in the background</Button>
              {attach && <UploadButton jobUid={uid} label="Attach a file" />}
            </div>
            {write.isPending && useAI && <p role="status" className="text-sm text-muted-foreground">{ai?.local ? 'The model is writing on this computer. This can take a minute or more.' : 'The model is writing.'}</p>}
            {ai?.ready ? (
              <label className="flex items-center justify-between gap-3 text-sm">
                <span>Improve the wording with AI<span className="block text-xs text-muted-foreground">
                  {ai.local ? `${ai.model}, on this computer.` : `Your profile, without contact details, is sent to ${ai.provider}.`} Lines that add anything to your profile are refused.</span></span>
                <Switch checked={wantsAI} onCheckedChange={setWantsAI} aria-label="Improve the wording with AI" />
              </label>
            ) : <p className="text-xs text-muted-foreground">Drafts use your own words, put in the best order for this job. AI wording is available when a model is.</p>}
          </>
        ) : <p className="text-sm text-muted-foreground"><Link className="text-primary underline" to="/profile">Fill in your profile</Link> first. Documents are written from it and from nothing else.</p>}
        {!!tips?.length && (
          <details className="text-sm">
            <summary className="cursor-pointer font-medium"><Lightbulb className="mr-1.5 inline size-4" aria-hidden />How to make your CV stronger for this job ({tips.length})</summary>
            <ul className="mt-2 list-disc space-y-1.5 pl-5 text-muted-foreground">{tips.map((tip) => <li key={tip}>{tip}</li>)}</ul>
          </details>
        )}
      </CardContent>
    </Card>
  )
}
