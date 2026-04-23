import ChatBot from '../components/ChatBot'

const gapAnalysisPrompts = [
  'Explain the high-severity gaps in our PCI DSS compliance',
  'What are the missing controls for Data Encryption Policy?',
  'How can we address the Incident Response Policy gaps?',
  'What recommendations do you have for Network Security Policy compliance?',
  'Analyze our overall compliance posture and suggest improvements',
]

// Admin RAG chat focused on gap-analysis style prompts.
const AdminChatbot = () => {
  return (
    <div className="px-4 sm:px-6 lg:px-8">
      <div className="mb-6">
        <h1 className="text-3xl font-bold text-gray-900 dark:text-slate-100">Chatbot</h1>
        <p className="mt-2 text-sm text-gray-600 dark:text-slate-400">
          Ask questions about policy gaps, compliance issues, and get AI-powered recommendations
        </p>
      </div>

      <div style={{ height: 'calc(100vh - 200px)', minHeight: '600px' }}>
        <ChatBot storageKey="gap" suggestedPrompts={gapAnalysisPrompts} />
      </div>
    </div>
  )
}

export default AdminChatbot
