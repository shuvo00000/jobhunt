import { ChartColumn } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Empty, Failed, Loading, PageHeader } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { WeeklyChart } from '@/components/weekly-chart'
import type { Advice, Analytics } from '@/lib/api'
import { sourceName } from '@/lib/format'
import { useApi } from '@/lib/hooks'

export default function AnalyticsPage() {
  const { data, error, refetch } = useApi<Analytics>('/analytics')
  if (error) return <Failed error={error} retry={refetch} />
  if (!data) return <Loading />
  const percent = (part: number) => (data.applications ? `${Math.round((part / data.applications) * 100)}%` : '')
  const funnel: [string, number][] = [['Applied', data.applications], ['Any reply', data.replies], ['Interview', data.interviews], ['Offer', data.offers]]
  return (
    <>
      <PageHeader title="Analytics" description="What your applications so far say. An application counts for every stage it reached, even if it ended in a rejection." />
      <Section title="What to do this week"><AdviceList items={data.priorities} empty="Nothing is pressing this week." /></Section>
      {!data.applications ? (
        <Empty icon={ChartColumn} title="No applications to analyse yet" action={<Button asChild><Link to="/applications">Open applications</Link></Button>}>Move an application to Applied, and it is counted here.</Empty>
      ) : (
        <>
          <div className="grid items-start gap-6 lg:grid-cols-2">
            <Section title="How far applications got">
              <ul className="space-y-3 text-sm">{funnel.map(([label, count]) => (
                <li key={label}><div className="flex justify-between"><span>{label}</span><span className="tabular-nums">{count} <span className="text-muted-foreground">{percent(count)}</span></span></div>
                  <div className="mt-1 h-2 rounded-full bg-muted"><div className="h-2 rounded-full bg-chart-1" style={{ width: percent(count) || 0 }} /></div></li>))}</ul>
              <p className="mt-4 text-sm text-muted-foreground">{data.waiting} still waiting for a reply.{data.reply_days !== null && ` Half of the replies came within ${data.reply_days} ${data.reply_days === 1 ? 'day' : 'days'}.`}</p>
            </Section>
            <Section title="Applications sent each week"><WeeklyChart data={data.weekly} /></Section>
          </div>
          <Section title="What the numbers suggest"><AdviceList items={data.advice} empty="No clear pattern yet. That is normal with few applications." /></Section>
          <div className="grid items-start gap-6 md:grid-cols-2">
            {data.groups.map((group) => (
              <Section key={group.title} title={group.title}>
                <table className="w-full text-left text-sm">
                  <thead className="text-muted-foreground"><tr><th className="pb-2 font-medium">Group</th><th className="pb-2 text-right font-medium">Sent</th><th className="pb-2 text-right font-medium">Interviews</th></tr></thead>
                  <tbody className="divide-y">{group.rows.map((row) => (
                    <tr key={row.name}><td className="py-1.5">{group.title === 'Source' ? sourceName(row.name) : row.name}</td><td className="py-1.5 text-right tabular-nums">{row.applications}</td>
                      <td className="py-1.5 text-right tabular-nums">{row.interviews} <span className="text-muted-foreground">{row.enough ? `(${Math.round((row.interviews / row.applications) * 100)}%)` : '(too few to compare)'}</span></td></tr>))}</tbody>
                </table>
              </Section>))}
          </div>
        </>
      )}
      <Section title="Interview practice">
        {data.practice.answered ? <p className="text-sm">{data.practice.answered} questions answered in the last two months{data.practice.average !== null && `, ${data.practice.average} out of 5 on average`}. {data.practice.practise.length > 0 && `Weakest: ${data.practice.practise.join(', ')}.`}</p>
          : <p className="text-sm text-muted-foreground">No practice in the last two months. <Link className="text-primary underline" to="/interviews">Start one</Link>.</p>}
      </Section>
    </>
  )
}

const Section = ({ title, children }: { title: string; children: ReactNode }) => <Card><CardHeader><CardTitle><h2>{title}</h2></CardTitle></CardHeader><CardContent>{children}</CardContent></Card>

function AdviceList({ items, empty }: { items: Advice[]; empty: string }) {
  if (!items.length) return <p className="text-sm text-muted-foreground">{empty}</p>
  return <ol className="space-y-3 text-sm">{items.map((item, index) => (
    <li key={item.title} className="flex gap-3"><span className="text-muted-foreground tabular-nums">{index + 1}</span><div><Link className="font-medium hover:text-primary hover:underline" to={item.link}>{item.title}</Link><p className="text-muted-foreground">{item.reason}</p></div></li>))}</ol>
}
