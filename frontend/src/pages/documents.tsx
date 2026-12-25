import { FileText } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { Empty, Failed, Loading, PageHeader } from '@/components/common'
import { DocumentRow, UploadButton } from '@/components/documents'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { DocumentSummary } from '@/lib/api'
import { useApi } from '@/lib/hooks'

export function DocumentsPage() {
  const navigate = useNavigate()
  const { data, error, refetch } = useApi<DocumentSummary[]>('/documents')
  if (error) return <Failed error={error} retry={refetch} />
  if (!data) return <Loading />
  const files = data.filter((item) => item.kind === 'upload'), written = data.filter((item) => item.kind !== 'upload')
  return (
    <>
      <PageHeader title="CV & Documents" description="Your original files are kept unchanged. CVs and letters written for a job stay drafts until you approve them.">
        <UploadButton label="Upload a CV" variant="default" onDone={(item) => navigate(`/documents/${item.id}`)} />
      </PageHeader>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle><h2>Written for a job</h2></CardTitle></CardHeader>
          <CardContent>{written.length ? <ul className="divide-y">{written.map((item) => <DocumentRow key={item.id} item={item} showJob />)}</ul>
            : <Empty icon={FileText} title="Nothing written yet" action={<Button asChild variant="outline"><Link to="/recommended">See recommended jobs</Link></Button>}>Open a job and choose Draft a CV or Draft a cover letter.</Empty>}</CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle><h2>Your files</h2></CardTitle></CardHeader>
          <CardContent>{files.length ? <ul className="divide-y">{files.map((item) => <DocumentRow key={item.id} item={item} showJob />)}</ul>
            : <Empty icon={FileText} title="No files yet">Upload your CV as a PDF or Word file, up to 5 MB. It can fill in your profile for you.</Empty>}</CardContent>
        </Card>
      </div>
    </>
  )
}
