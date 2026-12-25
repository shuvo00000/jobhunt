import { Component, type ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { reportError } from '@/lib/api'

/** Keeps the menu usable when one page has an error, instead of leaving an empty window. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  componentDidCatch(error: Error) {
    reportError(error)
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <div role="alert" className="space-y-3 rounded-xl border border-destructive/40 bg-destructive/10 p-6 text-sm">
        <p className="font-medium">This page had a problem</p>
        <p className="break-words text-muted-foreground">{this.state.error.message}</p>
        <Button size="sm" variant="outline" onClick={() => this.setState({ error: null })}>Try again</Button>
      </div>
    )
  }
}
