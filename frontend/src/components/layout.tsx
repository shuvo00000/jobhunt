import { Bookmark, Bot, Briefcase, ChartColumn, FileText, GraduationCap, KanbanSquare, LayoutDashboard, Menu, MessageCircle, MessagesSquare, Moon, Search, Settings, Sparkles, Sun, UserRound } from 'lucide-react'
import { Suspense, useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { Toaster } from 'sonner'
import { cn } from 'cn'
import { Loading } from '@/components/common'
import { ErrorBoundary } from '@/components/error-boundary'
import { Button } from '@/components/ui/button'
import { usePendingCount } from '@/lib/hooks'
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from '@/components/ui/sheet'

const NAV = [
  ['/', 'Overview', LayoutDashboard], ['/jobs', 'Discover Jobs', Search], ['/recommended', 'Recommended Jobs', Sparkles],
  ['/saved', 'Saved Jobs', Bookmark], ['/applications', 'Applications', KanbanSquare], ['/assistant', 'AI Assistant', MessageCircle],
  ['/profile', 'My Profile', UserRound], ['/documents', 'CV & Documents', FileText], ['/skills', 'Skill Gaps', GraduationCap],
  ['/interviews', 'Interview Preparation', MessagesSquare], ['/analytics', 'Analytics', ChartColumn],
  ['/automation', 'Automation Centre', Bot], ['/settings', 'Settings', Settings],
] as const

export function applyTheme(theme: string) {
  document.documentElement.classList.toggle('dark', theme === 'dark')
}
export const storedTheme = () => (localStorage.getItem('theme') === 'light' ? 'light' : 'dark')

export function Layout() {
  const [open, setOpen] = useState(false)
  const [theme, setTheme] = useState<'light' | 'dark'>(storedTheme)
  const { pathname } = useLocation()
  const changeTheme = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    localStorage.setItem('theme', next)
    applyTheme(next)
    setTheme(next)
  }
  const navigation = <Navigation theme={theme} changeTheme={changeTheme} />
  useEffect(() => {
    setOpen(false)
    window.scrollTo(0, 0)
  }, [pathname])
  return (
    <div className="min-h-svh lg:grid lg:grid-cols-[15rem_1fr]">
      <aside className="sticky top-0 hidden h-svh border-r border-sidebar-border bg-sidebar lg:block">{navigation}</aside>
      <div className="min-w-0">
        <div className="sticky top-0 z-20 flex items-center gap-2 border-b bg-background/90 px-4 py-2 backdrop-blur lg:hidden">
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild><Button size="icon" variant="ghost" aria-label="Open menu"><Menu /></Button></SheetTrigger>
            <SheetContent side="left" className="w-64 border-sidebar-border bg-sidebar p-0 text-sidebar-foreground">
              <SheetTitle className="sr-only">Menu</SheetTitle>
              <SheetDescription className="sr-only">Pages in JobHunt</SheetDescription>
              {navigation}
            </SheetContent>
          </Sheet>
          <span className="font-semibold">JobHunt</span>
        </div>
        <main className="mx-auto max-w-6xl space-y-6 p-4 sm:p-6 lg:p-8"><ErrorBoundary key={pathname}><Suspense fallback={<Loading rows={2} />}><Outlet /></Suspense></ErrorBoundary></main>
      </div>
      <Toaster richColors theme={theme} position="bottom-right" />
    </div>
  )
}

function Navigation({ theme, changeTheme }: { theme: 'light' | 'dark'; changeTheme: () => void }) {
  const waiting = usePendingCount()
  return (
    <div className="flex h-full flex-col gap-4 overflow-y-auto p-4 text-sidebar-foreground">
      <div className="flex items-center gap-2 px-2 pt-1 text-lg font-semibold text-white"><Briefcase className="size-5" aria-hidden /> JobHunt</div>
      <nav aria-label="Main" className="grow space-y-0.5">
        {NAV.map(([to, label, Icon]) => (
          <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => cn(
            'flex items-center gap-3 rounded-lg px-3 py-1.5 text-sm transition-colors hover:bg-sidebar-accent/60 hover:text-white',
            isActive && 'bg-sidebar-accent font-medium text-sidebar-accent-foreground')}>
            <Icon className="size-4" aria-hidden /> {label}
            {to === '/automation' && waiting > 0 && <span className="ml-auto rounded-full bg-primary px-1.5 text-xs font-medium text-primary-foreground"><span className="sr-only">, waiting for you: </span>{waiting}</span>}
          </NavLink>
        ))}
      </nav>
      <button type="button" onClick={changeTheme} className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm hover:bg-sidebar-accent/60 hover:text-white">
        {theme === 'dark' ? <Sun className="size-4" aria-hidden /> : <Moon className="size-4" aria-hidden />}
        {theme === 'dark' ? 'Light theme' : 'Dark theme'}
      </button>
    </div>
  )
}
