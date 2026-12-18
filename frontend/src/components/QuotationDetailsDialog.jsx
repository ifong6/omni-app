import { useEffect, useRef, useState } from 'react'
import { HiOutlineDocumentText, HiX } from 'react-icons/hi'
import { ArrowUp, Bot } from 'lucide-react'
import { useChatStore } from '../features/chat/state/chatSlice'
import { ChatMessageBubble } from '../features/chat/components/ChatMessageBubble'

/**
 * Two-mode modal for kicking off a quotation flow from the dashboard.
 *
 *   compose  →  job header + textarea + Cancel/Submit
 *   chat     →  compact header + message stream + reply input + Done
 *
 * Shares the global chat store (`useChatStore`) so `sendMessage` handles
 * direct-intent routing, interrupts, and human-feedback resumes for free.
 */
export default function QuotationDetailsDialog({ open, onClose, jobContext }) {
  const [mode, setMode] = useState('compose')
  const [details, setDetails] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [sessionStartIndex, setSessionStartIndex] = useState(0)
  const [reply, setReply] = useState('')
  const composeTextareaRef = useRef(null)
  const replyTextareaRef = useRef(null)
  const scrollAnchorRef = useRef(null)

  const messages = useChatStore((s) => s.messages)
  const loading = useChatStore((s) => s.loading)
  const sessionMessages = messages.slice(sessionStartIndex)

  // Reset local state whenever the dialog transitions closed → open, and wire ESC.
  useEffect(() => {
    if (!open) {
      setMode('compose')
      setDetails('')
      setSubmitting(false)
      setSessionStartIndex(0)
      setReply('')
      return
    }
    const t = setTimeout(() => composeTextareaRef.current?.focus(), 40)
    const onKey = (e) => {
      if (e.key === 'Escape' && !submitting) handleClose()
    }
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('keydown', onKey)
      clearTimeout(t)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  // Autoscroll the message list as new bubbles arrive.
  useEffect(() => {
    if (mode !== 'chat') return
    scrollAnchorRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [mode, sessionMessages.length, loading])

  if (!open) return null

  const handleClose = () => {
    const s = useChatStore.getState()
    if (s.pendingIntent) s.setPendingIntent(null)
    if (s.isWaitingForFeedback) s.setIsWaitingForFeedback(false)
    onClose()
  }

  const trimmedDetails = details.trim()
  const canSubmit = trimmedDetails.length > 0 && !submitting

  const handleSubmit = async () => {
    if (!canSubmit) return
    setSubmitting(true)
    try {
      const store = useChatStore.getState()
      const header = jobContext
        ? `Create quotation for job ${jobContext.jobNo} (client: ${jobContext.client}, project: ${jobContext.project}):\n\n`
        : ''
      const message = `${header}${trimmedDetails}`

      setSessionStartIndex(store.messages.length)
      store.setPendingIntent('quotation:create')
      setMode('chat')
      await store.sendMessage(message)
    } catch (err) {
      console.error('QuotationDetailsDialog submit failed:', err)
    } finally {
      setSubmitting(false)
    }
  }

  const trimmedReply = reply.trim()
  const canSendReply = trimmedReply.length > 0 && !loading

  const handleSendReply = async () => {
    if (!canSendReply) return
    const text = trimmedReply
    setReply('')
    try {
      await useChatStore.getState().sendMessage(text)
    } catch (err) {
      console.error('QuotationDetailsDialog reply failed:', err)
    }
  }

  const handleReplyKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSendReply()
    }
  }

  const isChat = mode === 'chat'
  const showLoadingBubble =
    isChat && loading && (sessionMessages.length === 0 || sessionMessages[sessionMessages.length - 1]?.role === 'user')

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={submitting ? undefined : handleClose}
      />

      <div
        role="dialog"
        aria-modal="true"
        aria-label="Create quotation"
        className={`relative bg-white rounded-2xl shadow-2xl w-full mx-4 flex flex-col animate-[scaleIn_0.2s_ease-out] ${
          isChat ? 'max-w-2xl max-h-[85vh]' : 'max-w-lg'
        }`}
      >
        <div className="flex items-start justify-between px-6 pt-6 pb-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-purple-100">
              <HiOutlineDocumentText className="h-4 w-4 text-purple-600" />
            </div>
            <div className="min-w-0">
              <h2 className="text-lg font-semibold text-gray-900">Create quotation</h2>
              {isChat && jobContext && (
                <p className="text-xs text-gray-500 truncate">
                  For job {jobContext.jobNo}
                  {jobContext.client ? ` • ${jobContext.client}` : ''}
                </p>
              )}
            </div>
          </div>
          <div className="flex items-center gap-2">
            {isChat && (
              <button
                onClick={handleClose}
                disabled={submitting}
                className="text-sm font-medium text-purple-700 hover:text-purple-900 transition-colors disabled:opacity-50"
              >
                Done
              </button>
            )}
            <button
              onClick={handleClose}
              disabled={submitting}
              className="text-gray-400 hover:text-gray-600 transition-colors disabled:opacity-50"
              aria-label="Close"
            >
              <HiX className="h-5 w-5" />
            </button>
          </div>
        </div>

        {!isChat && jobContext && (
          <div className="mx-6 mb-3 p-3 rounded-lg bg-gray-50 border border-gray-100 text-sm">
            <div className="text-[11px] font-medium uppercase tracking-wider text-gray-500 mb-1">
              For job
            </div>
            <div className="text-gray-900 font-medium">{jobContext.jobNo}</div>
            <div className="text-gray-600 text-xs mt-0.5">
              {jobContext.client}
              {jobContext.project ? ` • ${jobContext.project}` : ''}
            </div>
          </div>
        )}

        {!isChat && (
          <div className="px-6 pb-6">
            <label
              htmlFor="quotation-details"
              className="block text-sm font-medium text-gray-700 mb-1.5"
            >
              Describe the quotation items
            </label>
            <textarea
              id="quotation-details"
              ref={composeTextareaRef}
              value={details}
              onChange={(e) => setDetails(e.target.value)}
              disabled={submitting}
              rows={6}
              placeholder={'e.g. "Item 1: bracket calc, 3 pcs, MOP 12,000 each. Item 2: site survey, MOP 5,000."'}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-transparent resize-y disabled:opacity-50"
            />

            <div className="mt-5 flex gap-3">
              <button
                onClick={handleClose}
                disabled={submitting}
                className="flex-1 px-4 py-2.5 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 font-medium transition-colors disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={handleSubmit}
                disabled={!canSubmit}
                className="flex-1 px-4 py-2.5 bg-purple-600 text-white rounded-lg hover:bg-purple-700 font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {submitting ? 'Submitting…' : 'Submit'}
              </button>
            </div>
          </div>
        )}

        {isChat && (
          <>
            <div className="flex-1 overflow-y-auto px-6 py-3 space-y-3 border-t border-gray-100 bg-gray-50/40">
              {sessionMessages.length === 0 && !showLoadingBubble && (
                <p className="text-sm text-gray-400 text-center py-6">Sending…</p>
              )}
              {sessionMessages.map((msg) => (
                <ChatMessageBubble key={msg.id} message={msg} />
              ))}
              {showLoadingBubble && (
                <div className="flex items-start gap-2">
                  <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gray-100 text-gray-600">
                    <Bot className="h-4 w-4" />
                  </div>
                  <div className="rounded-xl bg-gray-100 px-3.5 py-2.5 text-sm text-gray-500">
                    <span className="inline-flex gap-1">
                      <span className="w-1.5 h-1.5 rounded-full bg-gray-400 animate-bounce" />
                      <span className="w-1.5 h-1.5 rounded-full bg-gray-400 animate-bounce [animation-delay:120ms]" />
                      <span className="w-1.5 h-1.5 rounded-full bg-gray-400 animate-bounce [animation-delay:240ms]" />
                    </span>
                  </div>
                </div>
              )}
              <div ref={scrollAnchorRef} />
            </div>

            <div className="px-6 py-4 border-t border-gray-100 flex items-end gap-2">
              <textarea
                ref={replyTextareaRef}
                value={reply}
                onChange={(e) => setReply(e.target.value)}
                onKeyDown={handleReplyKeyDown}
                rows={2}
                placeholder="Reply…"
                disabled={loading}
                className="flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-transparent resize-none disabled:opacity-50"
              />
              <button
                onClick={handleSendReply}
                disabled={!canSendReply}
                aria-label="Send reply"
                className="h-10 w-10 rounded-lg bg-purple-600 hover:bg-purple-700 text-white flex items-center justify-center transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <ArrowUp className="h-4 w-4" />
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
