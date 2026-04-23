import { ReactNode } from 'react'

interface TableProps {
  headers: string[]
  children: ReactNode
}

// Simple styled HTML table wrapper with header row and scrollable body.
const Table = ({ headers, children }: TableProps) => {
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full divide-y divide-gray-200 dark:divide-slate-600">
        <thead className="bg-gray-50 dark:bg-slate-700/50">
          <tr>
            {headers.map((header, index) => (
              <th
                key={index}
                className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-slate-400 uppercase tracking-wider"
              >
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="bg-white dark:bg-slate-800/50 divide-y divide-gray-200 dark:divide-slate-600">{children}</tbody>
      </table>
    </div>
  )
}

export default Table

