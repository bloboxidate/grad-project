import { useEffect, useState } from 'react'
import { apiJson, apiDownloadPolicyDocument } from '../api'
import Card from '../components/Card'
import Table from '../components/Table'

interface PolicyDocumentPublic {
  id: number
  document_name: string
  file_name: string
  created_at: string
}

// Employee view/download of analyzed policy documents (public list API).
const PolicyDocuments = () => {
  const [documents, setDocuments] = useState<PolicyDocumentPublic[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [viewingDocId, setViewingDocId] = useState<number | null>(null)
  const [viewText, setViewText] = useState<string | null>(null)
  const [viewError, setViewError] = useState<string | null>(null)

  useEffect(() => {
    apiJson<PolicyDocumentPublic[]>('/policy-documents')
      .then(setDocuments)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load documents'))
      .finally(() => setLoading(false))
  }, [])

  // Load policy body text for preview modal.
  const openView = async (id: number) => {
    setViewingDocId(id)
    setViewText(null)
    setViewError(null)
    try {
      const res = await apiJson<{ text: string }>(`/policy-documents/${id}/text`)
      setViewText(res.text)
    } catch (err) {
      setViewError(err instanceof Error ? err.message : 'Failed to load text')
    }
  }

  // Close preview modal.
  const closeView = () => {
    setViewingDocId(null)
    setViewText(null)
    setViewError(null)
  }

  // Client-side .txt download via API blob route.
  const handleDownload = async (doc: PolicyDocumentPublic) => {
    try {
      await apiDownloadPolicyDocument(doc.id, doc.file_name)
    } catch (err) {
      console.error(err)
      setError(err instanceof Error ? err.message : 'Download failed')
    }
  }

  // Table timestamp formatting.
  const formatDate = (s: string) => {
    try {
      return new Date(s).toLocaleDateString(undefined, {
        dateStyle: 'medium',
        timeStyle: 'short',
      })
    } catch {
      return s
    }
  }

  const viewingDoc = viewingDocId ? documents.find((d) => d.id === viewingDocId) : null

  return (
    <div className="px-4 sm:px-6 lg:px-8 max-w-[1600px] mx-auto">
      <div className="mb-8 pb-6 border-b border-slate-200/60 dark:border-slate-700/60">
        <h1 className="text-3xl font-bold text-gray-900 dark:text-slate-100">Policy Documents</h1>
        <p className="mt-2 text-sm text-gray-600 dark:text-slate-400">
          View policy documents uploaded by your organization. You can read the text and download as .txt.
        </p>
      </div>

      <Card title="Available policy documents">
        {loading && (
          <p className="text-sm text-gray-500 dark:text-slate-400 py-4">Loading…</p>
        )}
        {error && (
          <p className="text-sm text-red-600 dark:text-red-400 py-4">{error}</p>
        )}
        {!loading && !error && (
          <Table headers={['Document name', 'File name', 'Uploaded', 'Actions']}>
            {documents.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-6 py-4 text-sm text-gray-500 dark:text-slate-400">
                  No policy documents have been uploaded yet.
                </td>
              </tr>
            ) : (
              documents.map((doc) => (
                <tr key={doc.id} className="hover:bg-gray-50 dark:hover:bg-slate-700/50">
                  <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900 dark:text-slate-100">
                    {doc.document_name}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500 dark:text-slate-400">
                    {doc.file_name}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500 dark:text-slate-400">
                    {formatDate(doc.created_at)}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm">
                    <button
                      type="button"
                      onClick={() => openView(doc.id)}
                      className="text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 mr-4"
                    >
                      View as text
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDownload(doc)}
                      className="text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300"
                    >
                      Download
                    </button>
                  </td>
                </tr>
              ))
            )}
          </Table>
        )}
      </Card>

      {viewingDocId !== null && (
        <div className="fixed inset-0 bg-gray-600 bg-opacity-50 dark:bg-black/60 overflow-y-auto h-full w-full z-50">
          <div className="relative top-12 mx-auto p-5 border border-slate-200 dark:border-slate-600 w-11/12 md:w-3/4 lg:w-2/3 max-h-[80vh] shadow-lg rounded-md bg-white dark:bg-slate-800 flex flex-col">
            <div className="flex justify-between items-center mb-4 flex-shrink-0">
              <h3 className="text-lg font-medium text-gray-900 dark:text-slate-100">
                {viewingDoc?.document_name ?? 'Policy document'}
              </h3>
              <button
                type="button"
                onClick={closeView}
                className="text-gray-400 hover:text-gray-600 dark:text-slate-400 dark:hover:text-slate-200 text-xl"
              >
                ✕
              </button>
            </div>
            <div className="flex-1 overflow-y-auto border border-slate-200 dark:border-slate-600 rounded p-4 bg-gray-50 dark:bg-slate-700/50 min-h-[200px]">
              {viewError && (
                <p className="text-sm text-red-600 dark:text-red-400">{viewError}</p>
              )}
              {viewText !== null && (
                <pre className="whitespace-pre-wrap text-sm text-gray-800 dark:text-slate-200 font-sans">
                  {viewText}
                </pre>
              )}
              {viewText === null && !viewError && (
                <p className="text-sm text-gray-500 dark:text-slate-400">Loading…</p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default PolicyDocuments
