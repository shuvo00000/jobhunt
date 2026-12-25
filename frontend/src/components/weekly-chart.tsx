import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

export function WeeklyChart({ data }: { data: { week: string; applications: number }[] }) {
  const day = (week: string) => new Date(`${week}T00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
  return (
    <figure>
      <div className="h-52" aria-hidden>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart accessibilityLayer={false} data={data} margin={{ top: 8, right: 0, bottom: 0, left: -28 }}>
            <CartesianGrid vertical={false} stroke="var(--border)" />
            <XAxis dataKey="week" tickFormatter={day} tickLine={false} axisLine={false} tick={{ fill: 'var(--muted-foreground)', fontSize: 12 }} />
            <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: 'var(--muted-foreground)', fontSize: 12 }} />
            <Tooltip cursor={{ fill: 'var(--muted)' }} labelFormatter={(week) => `Week of ${day(String(week))}`}
              contentStyle={{ background: 'var(--popover)', border: '1px solid var(--border)', borderRadius: 8, color: 'var(--popover-foreground)' }}
              itemStyle={{ color: 'var(--popover-foreground)' }} />
            <Bar dataKey="applications" name="Applications" fill="var(--chart-1)" radius={[4, 4, 0, 0]} maxBarSize={28} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>Applications sent each week</caption>
        <thead><tr><th>Week of</th><th>Applications</th></tr></thead>
        <tbody>{data.map((week) => <tr key={week.week}><td>{day(week.week)}</td><td>{week.applications}</td></tr>)}</tbody>
      </table>
    </figure>
  )
}
