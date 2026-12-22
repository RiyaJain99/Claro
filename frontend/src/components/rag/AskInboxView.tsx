import { useEffect, useState } from 'react'
import { Check, Copy, Loader2, RefreshCw } from 'lucide-react'
import { api } from '../../api/client'
import type { AskResponse, RagStatus } from '../../types'
import CitedText from './CitedText'
import SourceList from './SourceList'
import { basedOn, errorMessage, senderName } from './utils'

type Props = {
    onOpenEmail: (emailId: string) => void
    onDraftReply: (emailId: string) => void
}

const DEMO_SUGGESTIONS = [
    'Which invoices are still unpaid?',
    'What did Sarah need before Monday?',
    'Who asked about SOC2 compliance?',
]
const GMAIL_SUGGESTIONS = [
    'Any bills or payments due soon?',
    'When is my next interview?',
    'What did I last send to my professor?',
]

/**
 * ASK YOUR INBOX - question answering over the user's own emails (RAG).
 * The answer only uses retrieved emails and cites them; each citation
 * links to its source card below, so every claim can be checked.
 */
export default function AskInboxView({ onOpenEmail, onDraftReply }: Props) {
    const [question, setQuestion] = useState('')
    const [asking, setAsking] = useState(false)
    const [result, setResult] = useState<AskResponse | null>(null)
    const [error, setError] = useState('')
    const [status, setStatus] = useState<RagStatus | null>(null)
    const [syncing, setSyncing] = useState(false)
    const [copied, setCopied] = useState(false)

    const loadStatus = () => api.ragStatus().then(setStatus).catch(() => setStatus(null))
    useEffect(() => { loadStatus() }, [])

    const ask = async (q: string) => {
        const text = q.trim()
        if (text.length < 2) return
        setQuestion(text)
        setAsking(true)
        setError('')
        setCopied(false)
        try {
            setResult(await api.ask(text))
        } catch (e) {
            setError(errorMessage(e, 'Something went wrong. Please try again.'))
        } finally {
            setAsking(false)
        }
    }

    const sync = async () => {
        setSyncing(true)
        try {
            await api.ragSync()
            await loadStatus()
        } catch (e) {
            setError(errorMessage(e, 'Sync failed.'))
        } finally {
            setSyncing(false)
        }
    }

    const copyAnswer = async () => {
        if (!result) return
        try {
            await navigator.clipboard.writeText(result.answer.replace(/\s?\[\d+\]/g, ''))
            setCopied(true)
            setTimeout(() => setCopied(false), 1600)
        } catch { /* clipboard blocked */ }
    }

    const suggestions = status?.mode === 'gmail' ? GMAIL_SUGGESTIONS : DEMO_SUGGESTIONS
    // Demo: nudge until the sent replies are loaded. Gmail: until a real sync has happened.
    const fewIndexed = !!status && (status.mode === 'demo' ? status.sent_indexed === 0 : status.emails_indexed < 20)

    // "Draft a reply to ..." goes to the first cited email from the inbox (not one the user sent).
    const replyTo = result?.found ? result.sources.find(s => s.source_type !== 'sent') : undefined
    const threads = result ? new Set(result.sources.map(s => s.thread_id || s.email_id)).size : 0

    return (
        <div className="flex-1 overflow-y-auto bg-background">
            <div className="max-w-[880px] mx-auto px-margin-desktop py-stack-lg flex flex-col gap-stack-lg">
                {/* Page title */}
                <section className="flex flex-wrap items-end justify-between gap-4 border-b border-outline-variant pb-6">
                    <div className="flex flex-col gap-1.5">
                        <h1 className="font-headline-md text-[32px] leading-10 font-semibold tracking-[-0.02em] text-on-surface">Ask your inbox</h1>
                        <p className="font-body-lg text-body-lg text-on-surface-variant">
                            Answers come only from your emails, with a link to every source.
                        </p>
                        {status && (
                            <p className="font-label-md text-label-md text-secondary tabular-nums mt-1">
                                Searching {status.emails_indexed} emails
                                {status.sent_indexed > 0 && ` · ${status.sent_indexed} sent`}
                                {status.attachments > 0 && ` · ${status.attachments} PDF${status.attachments === 1 ? '' : 's'}`}
                                {status.mode === 'demo' && ' · demo mailbox'}
                            </p>
                        )}
                    </div>
                    <button
                        onClick={sync}
                        disabled={syncing}
                        className="inline-flex items-center gap-2 px-4 h-9 rounded-lg border border-outline-variant bg-surface-container-lowest text-secondary font-label-md text-label-md font-semibold hover:bg-surface-container transition-colors disabled:opacity-50"
                    >
                        {syncing ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
                        {syncing ? 'Syncing…' : 'Sync for search'}
                    </button>
                </section>

                {fewIndexed && !syncing && (
                    <p className="font-body-md text-body-md text-on-surface-variant bg-surface-container-low border border-outline-variant rounded-lg px-4 py-3 -mt-2">
                        {status?.mode === 'demo'
                            ? 'Click "Sync for search" to load the full demo mailbox: more emails, sent replies and PDF attachments.'
                            : 'Click "Sync for search" to index your last 100 inbox emails, 50 sent emails and their PDF attachments.'}
                    </p>
                )}

                {/* Question */}
                <section className="flex flex-col gap-4">
                    <form onSubmit={e => { e.preventDefault(); ask(question) }} className="flex flex-col gap-2">
                        <label htmlFor="ask-q" className="font-label-md text-label-md font-semibold text-on-surface">Your question</label>
                        <div className="flex flex-col sm:flex-row gap-2">
                            <input
                                id="ask-q"
                                value={question}
                                onChange={e => setQuestion(e.target.value)}
                                placeholder="e.g. Which invoices are still unpaid, and when were they due?"
                                className="flex-1 min-w-0 h-11 px-4 rounded-lg border border-outline-variant bg-surface-container-lowest font-body-md text-body-md text-on-surface outline-none focus:border-primary focus:ring-1 focus:ring-primary"
                            />
                            <button
                                type="submit"
                                disabled={asking || question.trim().length < 2}
                                className="h-11 px-6 rounded-lg bg-primary text-on-primary font-label-md text-[14px] font-semibold hover:bg-primary-container transition-colors disabled:opacity-50 inline-flex items-center justify-center gap-2"
                            >
                                {asking && <Loader2 size={15} className="animate-spin" />}
                                Ask
                            </button>
                        </div>
                    </form>
                    <div className="flex flex-wrap items-center gap-2">
                        <span className="font-label-md text-label-md text-secondary">Try:</span>
                        {suggestions.map(s => (
                            <button
                                key={s}
                                type="button"
                                onClick={() => ask(s)}
                                className="px-4 py-1.5 rounded-full border border-outline-variant bg-surface-container-lowest text-on-surface font-body-md text-body-md hover:border-primary transition-colors"
                            >
                                {s}
                            </button>
                        ))}
                    </div>
                </section>

                {error && <p className="font-body-md text-body-md text-error">{error}</p>}

                {asking && (
                    <div className="bg-surface-container-lowest border border-outline-variant rounded-lg p-6 flex flex-col gap-3">
                        <div className="h-4 w-24 rounded skeleton-shimmer" />
                        <div className="h-4 w-full rounded skeleton-shimmer" />
                        <div className="h-4 w-3/4 rounded skeleton-shimmer" />
                    </div>
                )}

                {result && !asking && (
                    <>
                        {/* Answer */}
                        <section aria-label="Answer">
                            <article className="bg-surface-container-lowest border border-outline-variant rounded-lg p-6 flex flex-col gap-4">
                                <header className="flex items-center justify-between gap-4 border-b border-outline-variant pb-3">
                                    <span className="font-label-md text-label-md font-bold uppercase tracking-[0.08em] text-primary">Answer</span>
                                    {result.found && (
                                        <span className="font-label-md text-label-md text-secondary">{basedOn(result.sources)}</span>
                                    )}
                                </header>

                                <CitedText text={result.answer} className="font-body-lg text-body-lg leading-[26px] text-on-surface max-w-prose" />

                                {result.mode === 'extractive' && result.found && (
                                    <p className="font-label-md text-label-md text-secondary">
                                        AI answers are off (no GROQ_API_KEY), so this shows the closest matching sentence.
                                    </p>
                                )}

                                {result.found && (
                                    <footer className="flex flex-wrap items-center gap-2 pt-3 border-t border-outline-variant">
                                        <button
                                            onClick={copyAnswer}
                                            className="inline-flex items-center gap-2 h-10 px-4 rounded-lg border border-outline-variant bg-surface-container-lowest text-on-surface font-label-md text-[14px] font-semibold hover:bg-surface-container-low transition-colors"
                                        >
                                            {copied ? <Check size={15} className="text-primary" /> : <Copy size={15} className="text-primary" />}
                                            {copied ? 'Copied' : 'Copy answer'}
                                        </button>
                                        {replyTo && (
                                            <button
                                                onClick={() => onDraftReply(replyTo.email_id)}
                                                className="inline-flex items-center h-10 px-4 rounded-lg border border-outline-variant bg-surface-container-lowest text-on-surface font-label-md text-[14px] font-semibold hover:bg-surface-container-low transition-colors"
                                            >
                                                Draft a reply to {senderName(replyTo.sender)}
                                            </button>
                                        )}
                                    </footer>
                                )}
                            </article>
                        </section>

                        {/* Sources */}
                        {result.sources.length > 0 && (
                            <section aria-label="Sources" className="flex flex-col gap-4">
                                <div className="flex items-center justify-between border-b border-outline-variant pb-1.5">
                                    <h2 className="font-headline-sm text-[15px] leading-[22px] font-semibold text-on-surface">Sources</h2>
                                    <span className="font-label-md text-label-md text-secondary">
                                        {threads} matched thread{threads === 1 ? '' : 's'}
                                    </span>
                                </div>
                                <SourceList sources={result.sources} onOpenEmail={onOpenEmail} />
                            </section>
                        )}

                        <p className="font-body-md text-body-md text-on-surface-variant">
                            If the answer isn't in your emails, Claro says so instead of guessing.
                        </p>
                    </>
                )}
            </div>
        </div>
    )
}
