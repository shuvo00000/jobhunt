import { AlertTriangle, X, type LucideIcon } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { cn } from 'cn'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'

export function PageHeader({ title, description, children }: { title: string; description?: string; children?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-muted-foreground">{description}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </header>
  )
}

export function Empty({ icon: Icon, title, children, action }: { icon: LucideIcon; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed px-6 py-12 text-center">
      <Icon className="size-7 text-muted-foreground" aria-hidden />
      <p className="font-medium">{title}</p>
      {children && <div className="max-w-md text-sm text-muted-foreground">{children}</div>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  )
}

export function Failed({ error, retry }: { error: Error; retry: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-sm">
      <AlertTriangle className="size-4 shrink-0 text-destructive" aria-hidden />
      <span className="grow">{error.message}</span>
      <Button size="sm" variant="outline" onClick={retry}>Try again</Button>
    </div>
  )
}

export function Loading({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-3" role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, index) => <Skeleton key={index} className="h-24 w-full rounded-xl" />)}
    </div>
  )
}

export function Field({ label, hint, htmlFor, children, className }: { label: string; hint?: string; htmlFor?: string; children: ReactNode; className?: string }) {
  return (
    <div className={cn('space-y-1.5', className)}>
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  )
}

/** A select where an empty string means "any", which Radix does not allow as an item value. */
export function Choice({ label, value, onChange, options, any, className }: {
  label: string; value: string; onChange: (value: string) => void; options: [string, string][]; any?: string; className?: string
}) {
  return (
    <Select value={value || 'any'} onValueChange={(next) => onChange(next === 'any' ? '' : next)}>
      <SelectTrigger aria-label={label} className={cn('w-full', className)}><SelectValue /></SelectTrigger>
      <SelectContent>
        {any && <SelectItem value="any">{any}</SelectItem>}
        {options.map(([key, text]) => <SelectItem key={key} value={key}>{text}</SelectItem>)}
      </SelectContent>
    </Select>
  )
}

export function TagInput({ id, value, onChange, placeholder }: { id: string; value: string[]; onChange: (value: string[]) => void; placeholder?: string }) {
  const [text, setText] = useState('')
  const add = (raw: string) => {
    const fresh = raw.split(',').map((item) => item.trim()).filter(Boolean)
    if (fresh.length) onChange([...new Set([...value, ...fresh])])
    setText('')
  }
  return (
    <div className="space-y-2">
      <Input
        id={id} value={text} placeholder={placeholder}
        onChange={(event) => (event.target.value.includes(',') ? add(event.target.value) : setText(event.target.value))}
        onBlur={() => add(text)}
        onKeyDown={(event) => {
          if (event.key === 'Enter') {
            event.preventDefault()
            add(text)
          }
        }}
      />
      {/* The row is always there: if leaving the field pushed the page down, a click on Save would miss. */}
      <ul className="flex min-h-6 flex-wrap gap-1.5">
        {value.map((item) => (
          <li key={item} className="flex items-center gap-1 rounded-md bg-secondary py-0.5 pr-1 pl-2 text-sm">
            {item}
            <button type="button" aria-label={`Remove ${item}`} className="rounded p-0.5 text-muted-foreground hover:text-foreground"
              onClick={() => onChange(value.filter((other) => other !== item))}>
              <X className="size-3" />
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
