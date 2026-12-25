import { cn } from 'cn'
import type { CompanyBoard, Search } from '@/lib/api'
import { useApi } from '@/lib/hooks'

const field = (company: CompanyBoard) => (company.source === 'greenhouse' ? 'greenhouse_boards' : 'lever_sites')

export function withCompany(search: Search, company: CompanyBoard): Search {
  const name = field(company), boards = search[name]
  return {
    ...search, [name]: boards.includes(company.board) ? boards.filter((board) => board !== company.board) : [...boards, company.board],
    sources: search.sources.includes(company.source) ? search.sources : [...search.sources, company.source],
  }
}

export function CompanyPicker({ search, toggle }: { search: Search; toggle: (company: CompanyBoard) => void }) {
  const { data } = useApi<CompanyBoard[]>('/companies')
  return (
    <div role="group" aria-label="Companies" className="flex flex-wrap gap-1.5">
      {data?.map((company) => {
        const on = search[field(company)].includes(company.board)
        return <button key={company.board} type="button" aria-pressed={on} title={company.about} onClick={() => toggle(company)}
          className={cn('rounded-md border px-2.5 py-1 text-sm transition-colors hover:border-primary', on && 'border-primary bg-primary text-primary-foreground')}>{company.name}</button>
      })}
    </div>
  )
}
