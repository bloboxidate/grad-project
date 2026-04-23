import ChatBot from '../components/ChatBot'

const policyPrompts = [
  'What are the PCI DSS requirements for data encryption?',
  'Explain our internal policy on access control',
  'What is the incident response procedure?',
  'How do we handle data breaches?',
  'What are the ISO 27001 controls for information security?',
]

// Employee policy Q&A chat over uploaded corpus.
const PolicyChatbot = () => {
  return (
    <div className="px-4 sm:px-6 lg:px-8">
      <div className="mb-6">
        <h1 className="text-3xl font-bold text-gray-900 dark:text-slate-100">Policy Chatbot</h1>
        <p className="mt-2 text-sm text-gray-600 dark:text-slate-400">
          Ask questions about policies and compliance requirements
        </p>
      </div>

      <div style={{ height: '600px' }}>
        <ChatBot suggestedPrompts={policyPrompts} storageKey="policy" />
      </div>
    </div>
  )
}

export default PolicyChatbot

