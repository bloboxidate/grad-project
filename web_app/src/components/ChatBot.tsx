import { useState, useRef, useEffect } from 'react'
import ModelSelector, { type ModelsStatusResponse } from './ModelSelector'
import { apiJson } from '../api'

export interface RagCitation {
  policy_id: number
  policy_title: string
  policy_filename: string
  chunk_index: number
  page_number?: number | null
  similarity_score?: number | null
  section_hint?: string | null
  snippet?: string | null
}

interface Message {
  role: 'user' | 'assistant'
  content: string
  ragCitations?: RagCitation[]
  ragUsed?: boolean
  ragNoMatch?: boolean
  ragNotIndexed?: boolean
}

const CHAT_STORAGE_PREFIX = 'grc_chat_'

interface ChatBotProps {
  suggestedPrompts?: string[]
  /**
   * Optional context string (for example, selected frameworks)
   * that will be sent along with each message to the backend.
   */
  context?: string
  /**
   * Unique key for sessionStorage so each chatbot (e.g. policy vs gap) keeps its own history.
   * Default "default" -> grc_chat_default
   */
  storageKey?: string
}

type LocalModelChoice = 'primary' | 'validation'

const CHAT_TIMEOUT_MS = 15 * 60 * 1000 // 15 minutes

// Restore chat transcript from sessionStorage (validated shape).
function loadStoredMessages(storageKey: string): Message[] {
  try {
    const raw = sessionStorage.getItem(storageKey)
    if (!raw) return []
    const parsed = JSON.parse(raw) as unknown
    if (!Array.isArray(parsed)) return []
    return parsed.filter(
      (m): m is Message =>
        typeof m === 'object' &&
        m !== null &&
        ((m as Message).role === 'user' || (m as Message).role === 'assistant') &&
        typeof (m as Message).content === 'string',
    )
  } catch {
    return []
  }
}

// Persist transcript; ignore quota errors.
function saveMessages(storageKey: string, messages: Message[]) {
  try {
    sessionStorage.setItem(storageKey, JSON.stringify(messages))
  } catch {
    // ignore quota or other errors
  }
}

// Short label for RAG citation chips (page vs chunk index).
function citationLocationLabel(c: RagCitation): string {
  if (c.page_number != null) return `Page ${c.page_number}`
  return `Chunk ${c.chunk_index}`
}

// RAG-aware chat UI: model picker, file attach, `/api/chat` or `/api/chat-with-file`.
const ChatBot = ({
  suggestedPrompts = [],
  context,
  storageKey = 'default',
}: ChatBotProps) => {
  const chatStorageKey = CHAT_STORAGE_PREFIX + storageKey
  const [messages, setMessages] = useState<Message[]>(() =>
    loadStoredMessages(chatStorageKey),
  )
  const [input, setInput] = useState('')
  const [localModel, setLocalModel] = useState<LocalModelChoice>('primary')
  const [modelsStatus, setModelsStatus] = useState<ModelsStatusResponse | null>(null)
  const [modelChoice, setModelChoice] = useState<string>('local')
  const [isLoading, setIsLoading] = useState(false)
  const [attachedFile, setAttachedFile] = useState<File | null>(null)
  const [snippetOpen, setSnippetOpen] = useState<Record<string, boolean>>({})
  const fileInputRef = useRef<HTMLInputElement>(null)
  const scrollContainerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let cancelled = false
    apiJson<ModelsStatusResponse>('/models-status', { method: 'GET' })
      .then((data) => {
        if (!cancelled) setModelsStatus(data)
      })
      .catch(() => {
        // ignore — dropdown will fall back to generic labels
      })
    return () => {
      cancelled = true
    }
  }, [])

  // Display labels are intentionally hardcoded so the UI stays consistent regardless of the
  // raw model slug configured on the backend. The API contract is unchanged — the
  // values sent to the server are still "primary" / "validation".
  const llamaModelName = 'lama 3.1'
  const ciscoModelName = 'foundation sec'
  const ciscoAvailable = Boolean(
    modelsStatus?.policy_gap?.validation_local_model &&
      modelsStatus.policy_gap.validation_local_model.trim().length > 0,
  )
  const localModelDropdownEnabled = modelChoice === 'local'

  // Persist messages for the session (survives tab switch / navigation)
  useEffect(() => {
    saveMessages(chatStorageKey, messages)
  }, [chatStorageKey, messages])

  useEffect(() => {
    // Scroll only the chat container to bottom, not the whole page
    const el = scrollContainerRef.current
    if (el) {
      el.scrollTop = el.scrollHeight
    }
  }, [messages, isLoading])

  // Clear transcript, input, attachment, and sessionStorage bucket.
  const handleNewChat = () => {
    setMessages([])
    setInput('')
    setAttachedFile(null)
    setSnippetOpen({})
    try {
      sessionStorage.removeItem(chatStorageKey)
    } catch {
      // ignore
    }
  }

  // POST to /api/chat or /api/chat-with-file; append assistant message or error bubble.
  const handleSend = async () => {
    if (!input.trim() || isLoading) return

    const userMessage: Message = {
      role: 'user',
      content: attachedFile
        ? `${input} (attached: ${attachedFile.name})`
        : input,
    }
    setMessages((prev) => [...prev, userMessage])
    const currentInput = input
    const fileToSend = attachedFile
    setInput('')
    setAttachedFile(null)
    setIsLoading(true)

    try {
      const token = localStorage.getItem('token')
      const headers: HeadersInit = {}
      if (token) headers['Authorization'] = `Bearer ${token}`

      const localModelToSend = modelChoice === 'local' ? localModel : null
      const modelLabel =
        localModel === 'validation' ? ciscoModelName : llamaModelName

      let response: Response
      if (fileToSend) {
        const formData = new FormData()
        formData.append('message', currentInput)
        formData.append('model', modelLabel)
        if (context) formData.append('context', context)
        formData.append('model_choice', modelChoice)
        if (localModelToSend) formData.append('local_model', localModelToSend)
        formData.append('file', fileToSend)

        const controller = new AbortController()
        const timeoutId = setTimeout(() => controller.abort(), CHAT_TIMEOUT_MS)
        response = await fetch('/api/chat-with-file', {
          method: 'POST',
          headers,
          body: formData,
          signal: controller.signal,
        })
        clearTimeout(timeoutId)
      } else {
        const controller = new AbortController()
        const timeoutId = setTimeout(() => controller.abort(), CHAT_TIMEOUT_MS)
        response = await fetch('/api/chat', {
          method: 'POST',
          headers: { ...headers, 'Content-Type': 'application/json' },
          body: JSON.stringify({
            message: currentInput,
            model: modelLabel,
            context,
            model_choice: modelChoice,
            local_model: localModelToSend,
          }),
          signal: controller.signal,
        })
        clearTimeout(timeoutId)
      }

      if (!response.ok) {
        const errorText = await response.text()
        throw new Error(`Server error: ${response.status} - ${errorText}`)
      }

      const data = await response.json()
      const citations: RagCitation[] | undefined = Array.isArray(data.rag_citations)
        ? data.rag_citations.map((c: Record<string, unknown>) => ({
            policy_id: Number(c.policy_id),
            policy_title: String(c.policy_title ?? ''),
            policy_filename: String(c.policy_filename ?? ''),
            chunk_index: Number(c.chunk_index),
            page_number:
              c.page_number === null || c.page_number === undefined
                ? null
                : Number(c.page_number),
            similarity_score:
              c.similarity_score === null || c.similarity_score === undefined
                ? null
                : Number(c.similarity_score),
            section_hint:
              c.section_hint === null || c.section_hint === undefined
                ? null
                : String(c.section_hint),
            snippet:
              c.snippet === null || c.snippet === undefined ? null : String(c.snippet),
          }))
        : undefined

      const ragUsed = data.rag_used === true
      const ragNoMatch = data.rag_no_match === true
      const ragNotIndexed = data.rag_not_indexed === true

      const assistantMessage: Message = {
        role: 'assistant',
        content: data.response || data.message || 'No response received',
        ragUsed,
        ragNoMatch,
        ragNotIndexed,
        ...(citations && citations.length > 0 ? { ragCitations: citations } : {}),
      }
      setMessages((prev) => [...prev, assistantMessage])
    } catch (error) {
      let errorMessage = 'Error: Failed to get response from the chatbot.'
      if (error instanceof Error) {
        if (error.name === 'AbortError') {
          errorMessage =
            'Error: Request timed out (15 minutes). Try a shorter message or smaller file.'
        } else if (
          error.message.includes('ECONNREFUSED') ||
          error.message.includes('Failed to fetch')
        ) {
          errorMessage =
            'Error: Cannot connect to backend server. Make sure the backend is running. See README.md for instructions.'
        } else {
          errorMessage = `Error: ${error.message}`
        }
      }
      setMessages((prev) => [...prev, { role: 'assistant', content: errorMessage }])
    } finally {
      setIsLoading(false)
    }
  }

  // Fill composer from a chip (user still sends manually).
  const handleSuggestedPrompt = (prompt: string) => {
    setInput(prompt)
  }

  return (
    <div className="flex flex-col h-full bg-white dark:bg-slate-800 shadow rounded-lg border border-slate-200 dark:border-slate-700">
      <div className="p-4 border-b border-gray-200 dark:border-slate-600 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-end gap-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
              Select Model
            </label>
            <select
              value={localModel}
              onChange={(e) => setLocalModel(e.target.value as LocalModelChoice)}
              disabled={!localModelDropdownEnabled}
              title={
                localModelDropdownEnabled
                  ? 'Pick which local LM Studio model handles this chat'
                  : 'Local model selection only applies when the AI route is set to Local'
              }
              className="block w-full max-w-xs px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500 sm:text-sm bg-white dark:bg-slate-700 text-gray-900 dark:text-slate-100 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <option value="primary">{llamaModelName}</option>
              <option value="validation" disabled={!ciscoAvailable}>
                {ciscoModelName}
                {ciscoAvailable ? '' : ' (not configured)'}
              </option>
            </select>
          </div>
          <div className="pb-0.5">
            <ModelSelector value={modelChoice} onChange={setModelChoice} />
          </div>
        </div>
        <button
          type="button"
          onClick={handleNewChat}
          disabled={isLoading}
          className="self-end px-4 py-2 text-sm font-medium text-gray-700 dark:text-slate-200 bg-white dark:bg-slate-700 border border-gray-300 dark:border-slate-600 rounded-md hover:bg-gray-50 dark:hover:bg-slate-600 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 dark:focus:ring-offset-slate-800 disabled:opacity-50"
        >
          New chat
        </button>
      </div>

      <div ref={scrollContainerRef} className="flex-1 overflow-y-auto p-6 space-y-4">
        {messages.length === 0 && (
          <div className="text-center text-gray-500 dark:text-slate-400 mt-8">
            <p className="mb-4">Start a conversation by asking a question</p>
            {suggestedPrompts.length > 0 && (
              <div className="space-y-2">
                <p className="text-sm font-medium text-gray-700 dark:text-slate-300">
                  Suggested prompts:
                </p>
                {suggestedPrompts.map((prompt, index) => (
                  <button
                    key={index}
                    onClick={() => handleSuggestedPrompt(prompt)}
                    className="block w-full text-left px-4 py-2 text-sm text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded-md"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
        {messages.map((message, index) => (
          <div
            key={index}
            className={`flex ${
              message.role === 'user' ? 'justify-end' : 'justify-start'
            }`}
          >
            <div
              className={`max-w-xs lg:max-w-md px-4 py-2 rounded-lg ${
                message.role === 'user'
                  ? 'bg-blue-600 dark:bg-blue-500 text-white'
                  : 'bg-gray-100 dark:bg-slate-700 text-gray-900 dark:text-slate-100'
              }`}
            >
              <p className="text-sm whitespace-pre-wrap">{message.content}</p>
              {message.role === 'assistant' && message.ragNotIndexed === true && (
                <p className="mt-2 text-xs text-gray-500 dark:text-slate-500 italic">
                  Policy RAG index is empty — upload and index policies to enable grounded answers
                </p>
              )}
              {message.role === 'assistant' && message.ragNoMatch === true && (
                <p className="mt-2 text-xs text-gray-500 dark:text-slate-500 italic">
                  No relevant policy sections found for this question
                </p>
              )}
              {message.role === 'assistant' &&
                message.ragUsed === true &&
                message.ragCitations &&
                message.ragCitations.length > 0 && (
                  <div className="mt-2 pt-2 border-t border-gray-300/60 dark:border-slate-500/50 text-xs text-gray-600 dark:text-slate-400 space-y-2">
                    <span className="font-medium text-gray-700 dark:text-slate-300 block">
                      Policy sources
                    </span>
                    <ul className="list-none space-y-2 pl-0">
                      {message.ragCitations.map((c, ci) => {
                        const sk = `m${index}-c${ci}`
                        const loc = citationLocationLabel(c)
                        const open = snippetOpen[sk] === true
                        const hasSnippet = Boolean(c.snippet && c.snippet.length > 0)
                        return (
                          <li key={sk} className="border-l-2 border-slate-300 dark:border-slate-600 pl-2">
                            <div>
                              <span className="text-gray-800 dark:text-slate-200">
                                {c.policy_title}
                              </span>
                              <span className="text-gray-600 dark:text-slate-400">
                                {' '}
                                — {loc}
                                {c.section_hint ? ` — ${c.section_hint}` : ''}
                              </span>
                            </div>
                            {hasSnippet && (
                              <div className="mt-1">
                                <button
                                  type="button"
                                  onClick={() =>
                                    setSnippetOpen((o) => ({ ...o, [sk]: !open }))
                                  }
                                  className="text-[11px] text-blue-600 dark:text-blue-400 hover:underline"
                                >
                                  {open ? 'Hide snippet' : 'Show snippet'}
                                </button>
                                {open && (
                                  <p className="mt-1 ml-2 pl-2 border-l border-slate-400/50 text-[11px] text-gray-600 dark:text-slate-400 whitespace-pre-wrap italic">
                                    {c.snippet}
                                  </p>
                                )}
                              </div>
                            )}
                          </li>
                        )
                      })}
                    </ul>
                  </div>
                )}
            </div>
          </div>
        ))}
        {isLoading && (
          <div className="flex justify-start">
            <div className="bg-gray-100 dark:bg-slate-700 text-gray-900 dark:text-slate-100 max-w-xs lg:max-w-md px-4 py-2 rounded-lg">
              <p className="text-sm">Thinking...</p>
            </div>
          </div>
        )}
        <div />
      </div>

      <div className="border-t border-gray-200 dark:border-slate-600 p-4">
        {attachedFile && (
          <div className="mb-2 flex items-center gap-2 text-sm text-gray-600 dark:text-slate-400">
            <span>Attached: {attachedFile.name}</span>
            <button
              type="button"
              onClick={() => setAttachedFile(null)}
              className="text-red-600 dark:text-red-400 hover:text-red-800 dark:hover:text-red-300"
            >
              Remove
            </button>
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="file"
            ref={fileInputRef}
            className="hidden"
            accept=".pdf,.docx,.txt,.text"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) setAttachedFile(f)
              e.target.value = ''
            }}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={isLoading}
            className="px-3 py-2 text-sm border border-gray-300 dark:border-slate-600 rounded-md hover:bg-gray-50 dark:hover:bg-slate-600 disabled:opacity-50 text-gray-700 dark:text-slate-200"
          >
            Attach file
          </button>
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyPress={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                handleSend()
              }
            }}
            placeholder="Type your message..."
            className="flex-1 min-w-[200px] border border-gray-300 dark:border-slate-600 rounded-md px-4 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent bg-white dark:bg-slate-700 text-gray-900 dark:text-slate-100 placeholder-gray-400 dark:placeholder-slate-500"
            disabled={isLoading}
          />
          <button
            onClick={handleSend}
            disabled={isLoading || !input.trim()}
            className="bg-blue-600 dark:bg-blue-500 text-white px-6 py-2 rounded-md hover:bg-blue-700 dark:hover:bg-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 dark:focus:ring-offset-slate-800 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            Send
          </button>
        </div>
        <p className="mt-1 text-xs text-gray-500 dark:text-slate-400">
          You can attach PDF, DOCX, or TXT. Responses may take up to 15 minutes on slow hardware.
        </p>
      </div>
    </div>
  )
}

export default ChatBot
