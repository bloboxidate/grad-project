import { ReactNode } from 'react'

interface CardProps {
  title?: string
  children: ReactNode
  className?: string
}

// Shell card with optional title bar and themed border for dashboard panels.
const Card = ({ title, children, className = '' }: CardProps) => {
  return (
    <div className={`bg-white dark:bg-slate-800 rounded-xl border border-slate-200/80 dark:border-slate-700/80 shadow-sm shadow-slate-200/50 dark:shadow-slate-900/50 flex flex-col min-h-0 overflow-hidden ${className}`}>
      <div className="h-0.5 w-full bg-gradient-to-r from-blue-500/80 via-blue-400/60 to-transparent dark:from-blue-500/70 dark:via-blue-400/50 dark:to-transparent flex-shrink-0" />
      {title && (
        <div className="px-6 py-4 border-b border-slate-100 dark:border-slate-700 flex-shrink-0 bg-slate-50/30 dark:bg-slate-700/30">
          <h3 className="text-lg font-semibold text-slate-800 dark:text-slate-100">{title}</h3>
        </div>
      )}
      <div className="p-6 flex flex-col flex-1 min-h-0 text-slate-700 dark:text-slate-300">{children}</div>
    </div>
  )
}

export default Card

