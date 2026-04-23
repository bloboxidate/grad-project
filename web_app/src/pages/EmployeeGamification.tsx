import { useEffect, useMemo, useRef, useState } from 'react'
import Card from '../components/Card'
import { apiJson } from '../api'

interface GeneratedQuizListItem {
  id: number
  title: string
  source_type: string
  created_at: string
}

interface GeneratedQuizDetail {
  id: number
  title: string
  source_type: string
  created_at: string
  quiz_content: string
}

interface QuizQuestion {
  question: string
  options: string[]
  correct_index: number
}

interface QuizLeaderboardEntry {
  user_id: number
  email: string
  full_name: string | null
  total_score: number
}

const POINTS_PER_CORRECT = 10

const QUIZ_DEBUG = false

// Normalize API detail into a string (quiz_content / quizContent / stringified object).
function getQuizContentString(detail: GeneratedQuizDetail | null | undefined): string {
  if (!detail) {
    if (QUIZ_DEBUG) console.log('[Quiz] getQuizContentString: no detail')
    return ''
  }
  const d = detail as unknown as Record<string, unknown>
  const c = d.quiz_content ?? d.quizContent
  if (QUIZ_DEBUG) console.log('[Quiz] getQuizContentString: keys=', Object.keys(d), 'c type=', typeof c, 'c len=', typeof c === 'string' ? c.length : (c != null && typeof c === 'object' ? 'object' : 'other'))
  if (typeof c === 'string') {
    const out = c.replace(/^\uFEFF/, '').trim()
    if (QUIZ_DEBUG) console.log('[Quiz] getQuizContentString: returning string len=', out.length, 'preview=', out.slice(0, 80) + (out.length > 80 ? '...' : ''))
    return out
  }
  if (c != null && typeof c === 'object') {
    const out = JSON.stringify(c)
    if (QUIZ_DEBUG) console.log('[Quiz] getQuizContentString: stringified object len=', out.length)
    return out
  }
  const out = String(c ?? '')
  if (QUIZ_DEBUG) console.log('[Quiz] getQuizContentString: fallback string len=', out.length)
  return out
}

// Coerce editor/API quiz payload to a trimmed string for parsers.
function normalizeQuizContentInput(quizContent: string | Record<string, unknown> | null | undefined): string {
  if (quizContent == null) return ''
  if (typeof quizContent === 'object' && quizContent !== null && Array.isArray(quizContent.questions)) {
    return JSON.stringify(quizContent)
  }
  const s = typeof quizContent === 'string' ? quizContent : String(quizContent)
  return s.replace(/^\uFEFF/, '').trim()
}

// Insert missing `]` before correct_index when the model omits closing the options array.
function repairMissingOptionsArrayClose(jsonStr: string): string {
  return jsonStr.replace(/(?<!\]),\s*("correct_index"\s*:\s*\d+)/g, '],$1')
}

// Unwrap nested JSON / LM "output" wrappers until a questions array appears.
function parseToQuizObject(raw: string, depth = 0): { questions?: unknown[] } | null {
  if (depth > 8) return null
  let data: unknown = raw
  for (let d = 0; d < 4; d++) {
    if (typeof data === 'string') {
      try {
        data = JSON.parse(data) as unknown
      } catch {
        return null
      }
    } else {
      break
    }
  }
  if (!data || typeof data !== 'object') return null
  const o = data as Record<string, unknown>
  const q = o.questions ?? o.Questions
  if (Array.isArray(q)) return { questions: q }
  if (o.output && Array.isArray(o.output) && o.output.length > 0) {
    const first = o.output[0] as Record<string, unknown>
    const content = first?.content
    if (typeof content === 'string' && content.trim()) {
      return parseToQuizObject(content.trim(), depth + 1)
    }
  }
  return null
}

// Produce canonical `{"questions":[...]}` string from messy stored quiz text.
function extractQuizJsonString(quizContent: string): string | null {
  const raw = repairMissingOptionsArrayClose(normalizeQuizContentInput(quizContent))
  if (!raw) return null
  const obj = parseToQuizObject(raw)
  if (obj?.questions && Array.isArray(obj.questions)) {
    try {
      return JSON.stringify({ questions: obj.questions })
    } catch {
      return null
    }
  }
  return null
}

// Slice the first top-level `{ ... }` span for recovery parses.
function extractFirstJsonObject(str: string): string | null {
  const start = str.indexOf('{')
  if (start < 0) return null
  let depth = 0
  for (let i = start; i < str.length; i++) {
    if (str[i] === '{') depth++
    else if (str[i] === '}') {
      depth--
      if (depth === 0) return str.slice(start, i + 1)
    }
  }
  return null
}

// Generate a few bracket-closing variants for truncated model output.
function tryFixTruncatedJson(str: string): string[] {
  const candidates: string[] = []
  const t = str.trim()
  if (!t) return candidates
  if (t.endsWith(']}')) return candidates
  if (t.endsWith(',')) {
    candidates.push(t.slice(0, -1) + ']}')
  } else if (t.endsWith('}')) {
    candidates.push(t + ']}')
  } else {
    candidates.push(t + '}]}')
    candidates.push(t + ']}')
    candidates.push(t + '}')
  }
  return candidates
}

// Full employee quiz parser: repairs, truncation retries, and option normalization.
function parseQuizQuestions(quizContent: string | Record<string, unknown> | null | undefined): QuizQuestion[] | null {
  const raw = repairMissingOptionsArrayClose(normalizeQuizContentInput(quizContent))
  if (QUIZ_DEBUG) console.log('[Quiz] parseQuizQuestions: raw len=', raw?.length ?? 0, 'preview=', raw?.slice(0, 60) ?? 'null')
  if (!raw) return null
  // Single parse attempt with label for debug logging.
  const tryParse = (str: string, label: string): QuizQuestion[] | null => {
    try {
      str = repairMissingOptionsArrayClose(str)
      let data: { questions?: unknown[] } | string | undefined
      try {
        let parsed: unknown = JSON.parse(str) as unknown
        for (let u = 0; u < 4 && typeof parsed === 'string'; u++) {
          parsed = JSON.parse(parsed) as unknown
        }
        data = parsed as { questions?: unknown[] }
        if (QUIZ_DEBUG) console.log('[Quiz] parseQuizQuestions tryParse', label, 'JSON.parse ok, data type=', typeof data, 'has questions=', !!(data && typeof data === 'object' && 'questions' in data && Array.isArray((data as { questions?: unknown[] }).questions)))
      } catch (e1) {
        if (QUIZ_DEBUG) console.log('[Quiz] parseQuizQuestions tryParse', label, 'JSON.parse failed', e1)
        const looksTruncated = str.trimStart().startsWith('{"questions"') && !str.trimEnd().endsWith(']}')
        if (looksTruncated) {
          for (const fixed of tryFixTruncatedJson(str)) {
            try {
              data = JSON.parse(fixed) as { questions?: unknown[] }
              if (QUIZ_DEBUG) console.log('[Quiz] parseQuizQuestions tryParse', label, 'recovered from truncation')
              break
            } catch {
              continue
            }
          }
        }
        if (data === undefined) {
          const extracted = extractFirstJsonObject(str)
          if (!extracted) return null
          data = JSON.parse(extracted) as { questions?: unknown[] }
        }
      }
      if (data === undefined) return null
      if (typeof data === 'string') data = JSON.parse(data) as { questions?: unknown[] }
      const qList =
        data && typeof data === 'object'
          ? ((data as { questions?: unknown; Questions?: unknown }).questions ??
            (data as { Questions?: unknown }).Questions)
          : undefined
      if (!qList || !Array.isArray(qList)) {
        if (QUIZ_DEBUG) console.log('[Quiz] parseQuizQuestions tryParse', label, 'no questions array')
        return null
      }
      const out: QuizQuestion[] = []
      for (const q of qList as Record<string, unknown>[]) {
        if (!q || typeof q !== 'object') continue
        const question = String((q as { question?: unknown }).question ?? '').trim()
        const rawOpts = (q as { options?: unknown; choices?: unknown }).options ?? (q as { choices?: unknown }).choices
        const fullOpts = Array.isArray(rawOpts)
          ? rawOpts.map((o) => String(o).trim()).filter(Boolean)
          : []
        let correct_index = Number((q as { correct_index?: unknown }).correct_index)
        if (!Number.isFinite(correct_index)) {
          correct_index = Number((q as { correctIndex?: unknown }).correctIndex)
        }
        if (!Number.isFinite(correct_index)) correct_index = 0
        if (fullOpts.length > 0) {
          correct_index = Math.max(0, Math.min(Math.floor(correct_index), fullOpts.length - 1))
        }
        const options = fullOpts.slice(0, 4)
        if (correct_index >= options.length) {
          correct_index = Math.max(0, options.length - 1)
        }
        if (!question || options.length < 2) continue
        out.push({
          question,
          options,
          correct_index,
        })
      }
      if (QUIZ_DEBUG) console.log('[Quiz] parseQuizQuestions tryParse', label, 'SUCCESS questions count=', out.length)
      return out.length > 0 ? out : null
    } catch (e2) {
      if (QUIZ_DEBUG) console.log('[Quiz] parseQuizQuestions tryParse', label, 'catch', e2)
      return null
    }
  }
  const jsonStr = extractQuizJsonString(raw) || raw
  let result = tryParse(jsonStr, 'jsonStr') ?? tryParse(raw, 'raw')
  if (!result) {
    for (const fixed of tryFixTruncatedJson(raw)) {
      result = tryParse(fixed, 'truncatedFix')
      if (result) break
    }
  }
  if (QUIZ_DEBUG) console.log('[Quiz] parseQuizQuestions result=', result ? result.length + ' questions' : 'null')
  return result
}

// Employee: list quizzes, take quiz, leaderboard, progress APIs.
const EmployeeGamification = () => {
  const [quizzes, setQuizzes] = useState<GeneratedQuizListItem[]>([])
  const [leaderboard, setLeaderboard] = useState<QuizLeaderboardEntry[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [viewingQuizId, setViewingQuizId] = useState<number | null>(null)
  const [quizDetail, setQuizDetail] = useState<GeneratedQuizDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)

  // Interactive quiz state (questions derived from quizDetail below)
  const [currentIndex, setCurrentIndex] = useState(0)
  const [selectedOption, setSelectedOption] = useState<number | null>(null)
  const [points, setPoints] = useState(0)
  const [answered, setAnswered] = useState(false)
  const [quizComplete, setQuizComplete] = useState(false)
  const [submittingScore, setSubmittingScore] = useState(false)
  const restoredProgressRef = useRef(false)

  // Refresh leaderboard strip after a completed quiz.
  const loadLeaderboard = () => {
    apiJson<QuizLeaderboardEntry[]>('/quiz/leaderboard', { method: 'GET' })
      .then(setLeaderboard)
      .catch(() => setLeaderboard([]))
  }

  useEffect(() => {
    setLoading(true)
    Promise.all([
      apiJson<GeneratedQuizListItem[]>('/quiz/generated', { method: 'GET' }),
      apiJson<QuizLeaderboardEntry[]>('/quiz/leaderboard', { method: 'GET' }),
    ])
      .then(([q, lb]) => {
        setQuizzes(q)
        setLeaderboard(lb)
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load'))
      .finally(() => setLoading(false))
  }, [])

  // Fetch quiz detail and reset interactive state.
  const openQuiz = async (id: number) => {
    restoredProgressRef.current = false
    setViewingQuizId(id)
    setQuizDetail(null)
    setCurrentIndex(0)
    setSelectedOption(null)
    setPoints(0)
    setAnswered(false)
    setQuizComplete(false)
    setDetailLoading(true)
    try {
      const data = await apiJson<GeneratedQuizDetail>(`/quiz/generated/${id}`)
      if (QUIZ_DEBUG) {
        const d = data as unknown as Record<string, unknown>
        console.log('[Quiz] openQuiz API response keys=', Object.keys(d))
        console.log('[Quiz] openQuiz quiz_content type=', typeof d.quiz_content, 'quizContent type=', typeof d.quizContent)
        const c = d.quiz_content ?? d.quizContent
        console.log('[Quiz] openQuiz content len=', typeof c === 'string' ? c.length : (c && typeof c === 'object' ? JSON.stringify(c).length : 'n/a'))
        if (typeof c === 'string') console.log('[Quiz] openQuiz content preview=', c.slice(0, 100) + (c.length > 100 ? '...' : ''))
      }
      setQuizDetail(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load quiz')
    } finally {
      setDetailLoading(false)
    }
  }

  // Derive questions from quizDetail: get content as string then parse (same content we show as "raw")
  const quizContentString = getQuizContentString(quizDetail)
  const quizQuestions = useMemo(() => {
    if (QUIZ_DEBUG) console.log('[Quiz] useMemo: quizContentString len=', quizContentString.length, 'quizDetail present=', !!quizDetail)
    if (!quizContentString) return []
    return parseQuizQuestions(quizContentString) ?? []
  }, [quizContentString])
  if (QUIZ_DEBUG && quizDetail) {
    console.log('[Quiz] render: quizQuestions.length=', quizQuestions.length, 'isInteractiveQuiz=', quizQuestions.length > 0)
  }

  // Restore saved progress once when quiz and questions are loaded
  const questionCount = quizQuestions.length
  useEffect(() => {
    if (!viewingQuizId || !quizDetail || questionCount === 0 || restoredProgressRef.current) return
    let cancelled = false
    const quizId = viewingQuizId
    const total = questionCount
    apiJson<{ current_index: number; points: number }>(`/quiz/generated/${quizId}/progress`, { method: 'GET' })
      .then((progress) => {
        if (cancelled) return
        restoredProgressRef.current = true
        const idx = Math.max(0, Math.min(progress.current_index, total - 1))
        setCurrentIndex(idx)
        setPoints(Math.max(0, progress.points))
      })
      .catch(() => {})
    return () => { cancelled = true }
  }, [viewingQuizId, quizDetail, questionCount])

  // Close modal without persisting (progress saved in handleCloseQuiz when needed).
  const closeQuiz = () => {
    setViewingQuizId(null)
    setQuizDetail(null)
    setQuizComplete(false)
  }

  // Persist partial progress then close.
  const handleCloseQuiz = async () => {
    if (
      viewingQuizId !== null &&
      !quizComplete &&
      quizQuestions.length > 0 &&
      (currentIndex > 0 || points > 0)
    ) {
      try {
        await apiJson(`/quiz/generated/${viewingQuizId}/progress`, {
          method: 'PUT',
          body: JSON.stringify({ current_index: currentIndex, points }),
        })
      } catch {
        // ignore
      }
    }
    closeQuiz()
  }

  // Lock selection and award points if correct.
  const handleAnswer = () => {
    if (quizQuestions.length === 0 || selectedOption === null || answered) return
    const q = quizQuestions[currentIndex]
    const correct = selectedOption === q.correct_index
    if (correct) setPoints((p) => p + POINTS_PER_CORRECT)
    setAnswered(true)
  }

  // Advance or mark quiz complete.
  const handleNext = () => {
    if (currentIndex + 1 >= quizQuestions.length) {
      setQuizComplete(true)
      return
    }
    setCurrentIndex((i) => i + 1)
    setSelectedOption(null)
    setAnswered(false)
  }

  // POST final score and refresh leaderboard.
  const submitScore = async () => {
    if (viewingQuizId === null || submittingScore) return
    setSubmittingScore(true)
    try {
      await apiJson(`/quiz/generated/${viewingQuizId}/complete`, {
        method: 'POST',
        body: JSON.stringify({ score: points }),
      })
      loadLeaderboard()
      closeQuiz()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save score')
    } finally {
      setSubmittingScore(false)
    }
  }

  // List card timestamps.
  const formatDate = (iso: string) => {
    if (!iso) return '—'
    return new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
  }

  const isInteractiveQuiz = quizQuestions.length > 0
  const currentQuestion = quizQuestions[currentIndex]
  const progressPercent = quizQuestions.length > 0 ? ((currentIndex + (answered ? 1 : 0)) / quizQuestions.length) * 100 : 0

  return (
    <div className="px-4 sm:px-6 lg:px-8 max-w-[1600px] mx-auto">
      <div className="mb-8 pb-6 border-b border-slate-200/60 dark:border-slate-700/60">
        <h1 className="text-3xl font-bold text-gray-900 dark:text-slate-100">Quizzes</h1>
        <p className="mt-2 text-sm text-gray-600 dark:text-slate-400">
          Take quizzes and earn points. Your total appears on the leaderboard.
        </p>
      </div>

      {/* Quiz Leaderboard */}
      <Card title="Quiz leaderboard" className="mb-8">
        <p className="text-sm text-gray-500 dark:text-slate-400 mb-3">
          Total quiz points (10 points per correct answer)
        </p>
        {leaderboard.length === 0 ? (
          <p className="text-sm text-gray-500 dark:text-slate-400 py-2">No scores yet. Take a quiz to appear here.</p>
        ) : (
          <div className="flex flex-wrap gap-4">
            {leaderboard.slice(0, 10).map((entry, index) => (
              <div
                key={entry.user_id}
                className="flex items-center gap-2 px-4 py-2 rounded-lg bg-slate-100 dark:bg-slate-700/50 border border-slate-200 dark:border-slate-600"
              >
                <span className="text-sm font-medium text-gray-500 dark:text-slate-400 w-6">#{index + 1}</span>
                <span className="text-sm font-medium text-gray-900 dark:text-slate-100">
                  {entry.full_name || entry.email}
                </span>
                <span className="inline-flex items-center gap-1 text-amber-600 dark:text-amber-400 font-semibold">
                  <span className="text-lg" aria-hidden>🪙</span>
                  {entry.total_score}
                </span>
              </div>
            ))}
          </div>
        )}
      </Card>

      {loading && <p className="text-gray-600 dark:text-slate-400">Loading...</p>}
      {error && <p className="text-red-600 dark:text-red-400 mb-4">{error}</p>}

      {!loading && (
        <Card title="Available quizzes">
          {quizzes.length === 0 ? (
            <p className="text-sm text-gray-500 dark:text-slate-400 py-4">
              No quizzes have been generated yet. Check back later.
            </p>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {quizzes.map((quiz) => (
                <div
                  key={quiz.id}
                  className="rounded-lg border border-slate-200 dark:border-slate-600 p-4 bg-white dark:bg-slate-800/50 hover:border-blue-300 dark:hover:border-blue-600 transition-colors"
                >
                  <h3 className="text-base font-medium text-gray-900 dark:text-slate-100 mb-1">{quiz.title}</h3>
                  <p className="text-xs text-gray-500 dark:text-slate-400 mb-3">
                    {quiz.source_type === 'cybersecurity_awareness' ? 'Cybersecurity awareness' : 'Policy-based'} ·{' '}
                    {formatDate(quiz.created_at)}
                  </p>
                  <button
                    type="button"
                    onClick={() => openQuiz(quiz.id)}
                    className="w-full px-4 py-2 rounded-md text-sm font-medium bg-blue-600 dark:bg-blue-500 text-white hover:bg-blue-700 dark:hover:bg-blue-600"
                  >
                    Take quiz
                  </button>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {/* Quiz modal: interactive or fallback raw */}
      {viewingQuizId !== null && (
        <div
          className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
          onClick={!quizComplete ? handleCloseQuiz : undefined}
          role="dialog"
          aria-modal="true"
          aria-label="Quiz"
        >
          <div
            className="bg-white dark:bg-slate-800 rounded-xl shadow-xl max-w-xl w-full max-h-[90vh] flex flex-col border border-slate-200 dark:border-slate-700"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 dark:border-slate-700 flex-shrink-0">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-slate-100 truncate pr-2">
                {quizDetail ? quizDetail.title : 'Quiz'}
              </h3>
              <div className="flex items-center gap-3 flex-shrink-0">
                <span className="inline-flex items-center gap-1 text-amber-600 dark:text-amber-400 font-bold text-lg">
                  <span aria-hidden>🪙</span>
                  {points}
                </span>
                {!quizComplete && (
                  <button
                    type="button"
                    onClick={handleCloseQuiz}
                    className="text-gray-400 hover:text-gray-600 dark:hover:text-slate-300 text-xl leading-none"
                    aria-label="Close"
                  >
                    ×
                  </button>
                )}
              </div>
            </div>

            {/* Progress bar */}
            {isInteractiveQuiz && (
              <div className="px-6 pt-3 flex-shrink-0">
                <div className="h-2.5 w-full bg-slate-200 dark:bg-slate-600 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-blue-500 dark:bg-blue-400 transition-all duration-500 ease-out rounded-full"
                    style={{ width: `${progressPercent}%` }}
                  />
                </div>
                <p className="text-xs text-gray-500 dark:text-slate-400 mt-1.5">
                  Question {Math.min(currentIndex + 1, quizQuestions.length)} of {quizQuestions.length}
                </p>
              </div>
            )}

            <div className="flex-1 overflow-y-auto p-6">
              {detailLoading && <p className="text-sm text-gray-500 dark:text-slate-400">Loading...</p>}

              {!detailLoading && quizComplete && isInteractiveQuiz && (
                <div className="text-center py-6 animate-quiz-card-in">
                  <div className="inline-flex items-center justify-center w-16 h-16 rounded-full bg-amber-100 dark:bg-amber-900/30 mb-4">
                    <span className="text-3xl" aria-hidden>🏆</span>
                  </div>
                  <p className="text-2xl font-bold text-gray-900 dark:text-slate-100 mb-2">
                    You scored {points} points!
                  </p>
                  <p className="text-sm text-gray-600 dark:text-slate-400 mb-6">
                    {points / POINTS_PER_CORRECT} out of {quizQuestions.length} correct
                  </p>
                  <button
                    type="button"
                    onClick={submitScore}
                    disabled={submittingScore}
                    className="px-6 py-3 rounded-xl bg-amber-500 hover:bg-amber-600 text-white font-medium disabled:opacity-50 shadow-md hover:shadow-lg transition-all duration-200 active:scale-[0.98]"
                  >
                    {submittingScore ? 'Saving…' : 'Save score & close'}
                  </button>
                </div>
              )}

              {!detailLoading && !quizComplete && isInteractiveQuiz && currentQuestion && (
                <div key={currentIndex} className="space-y-5 animate-quiz-card-in">
                  {/* Question card */}
                  <div className="rounded-xl border-2 border-slate-200 dark:border-slate-600 bg-slate-50 dark:bg-slate-800/80 shadow-sm p-5">
                    <p className="text-base font-semibold text-gray-900 dark:text-slate-100 leading-snug">
                      {currentQuestion.question}
                    </p>
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-2">
                      Question {currentIndex + 1} of {quizQuestions.length}
                    </p>
                  </div>

                  {/* Options as cards/buttons */}
                  <div className="space-y-3">
                    <p className="text-sm font-medium text-slate-600 dark:text-slate-300">Choose one answer</p>
                    <div className="grid gap-3">
                      {currentQuestion.options.map((opt, idx) => {
                        const isSelected = selectedOption === idx
                        const isCorrect = currentQuestion.correct_index === idx
                        const showResult = answered && (isCorrect || isSelected)
                        let optionClass =
                          'w-full text-left px-4 py-3.5 rounded-xl border-2 transition-all duration-200 ease-out ' +
                          'hover:shadow-md active:scale-[0.99] '
                        if (answered) {
                          if (showResult) {
                            optionClass += isCorrect
                              ? 'border-green-500 bg-green-50 dark:bg-green-900/25 text-green-800 dark:text-green-200 shadow-sm '
                              : isSelected
                                ? 'border-red-400 bg-red-50 dark:bg-red-900/25 text-red-800 dark:text-red-200 shadow-sm '
                                : 'border-slate-200 dark:border-slate-600 opacity-50 '
                          } else {
                            optionClass += 'border-slate-200 dark:border-slate-600 opacity-50 '
                          }
                        } else {
                          optionClass += isSelected
                            ? 'border-blue-500 bg-blue-50 dark:bg-blue-900/30 text-blue-800 dark:text-blue-200 shadow-md scale-[1.01] '
                            : 'border-slate-200 dark:border-slate-600 hover:border-slate-300 dark:hover:border-slate-500 hover:bg-slate-100 dark:hover:bg-slate-700/50 '
                        }
                        return (
                          <button
                            key={idx}
                            type="button"
                            onClick={() => !answered && setSelectedOption(idx)}
                            disabled={answered}
                            className={optionClass}
                          >
                            <span className="inline-flex items-center gap-2">
                              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-slate-200/80 dark:bg-slate-600/80 text-sm font-bold text-slate-700 dark:text-slate-200">
                                {String.fromCharCode(65 + idx)}
                              </span>
                              <span>{opt}</span>
                              {answered && isCorrect && (
                                <span className="ml-auto text-green-600 dark:text-green-400 font-medium">✓ Correct</span>
                              )}
                              {answered && isSelected && !isCorrect && (
                                <span className="ml-auto text-red-600 dark:text-red-400 font-medium">✗ Incorrect</span>
                              )}
                            </span>
                          </button>
                        )
                      })}
                    </div>
                  </div>

                  {/* Actions */}
                  <div className="flex gap-3 pt-2">
                    {!answered ? (
                      <button
                        type="button"
                        onClick={handleAnswer}
                        disabled={selectedOption === null}
                        className="px-5 py-2.5 rounded-xl bg-blue-600 text-white font-medium shadow-md hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-all duration-200 hover:shadow-lg active:scale-[0.98]"
                      >
                        Submit answer
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={handleNext}
                        className="px-5 py-2.5 rounded-xl bg-slate-700 dark:bg-slate-600 text-white font-medium shadow-md hover:bg-slate-600 dark:hover:bg-slate-500 transition-all duration-200 hover:shadow-lg active:scale-[0.98]"
                      >
                        {currentIndex + 1 >= quizQuestions.length ? 'See results' : 'Next question'}
                      </button>
                    )}
                  </div>
                </div>
              )}

              {!detailLoading && !isInteractiveQuiz && quizDetail && (
                <>
                  <p className="text-sm text-gray-500 dark:text-slate-400 mb-2">
                    This quiz could not be loaded as an interactive quiz. Raw content:
                  </p>
                  <pre className="whitespace-pre-wrap text-sm text-gray-800 dark:text-slate-200 font-sans">
                    {getQuizContentString(quizDetail)}
                  </pre>
                  <button
                    type="button"
                    onClick={closeQuiz}
                    className="mt-4 px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-600"
                  >
                    Close
                  </button>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default EmployeeGamification
