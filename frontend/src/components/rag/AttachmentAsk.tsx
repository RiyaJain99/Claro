import { useEffect, useState, type FormEvent } from 'react'
import { CheckCircle2, FileText, Loader2 } from 'lucide-react'
import { api } from '../../api/client'
import type { AskResponse, AttachmentInfo, RagSource } from '../../types'
import CitedText from './CitedText'
import { errorMessage, excerpt, formatBytes, sourceTitle } from './utils'

/** "Email + PDF page 2" - what the answer was built from. */
function builtFrom(sources: RagSource[]) {
    const parts: string[] = []
    if (sources.some(s => s.source_type !== 'attachment')) parts.push('Email')
    const pages = [...new Set(sources.filter(s => s.source_type === 'attachment').map(s => s.page))]
    if (pages.length) parts.push(`PDF page${pages.length > 1 ? 's' : ''} ${pages.join(', ')}`)
    return parts.join(' + ')
}

/**
 * Render with key={emailId} so each email starts with an empty question box.
 *
 * QUESTIONS ABOUT ATTACHMENTS - shown under an email that has PDFs.
 * The search is limited to this one email and its attachments, so answers
 * can cite "Q3_Roadmap.pdf, page 2" instead of the user reading the whole file.
 */
export default function AttachmentAsk({ emailId }: { emailId: string }) {
    const [attachments, setAttachments] = useState<AttachmentInfo[]>([])
    const [question, setQuestion] = useState('')
    const [asking, setAsking] = useState(false)
    const [result, setResult] = useState<AskResponse | null>(null)
    const [error, setError] = useState('')

    useEffect(() => {
        api.getAttachments(emailId).then(setAttachments).catch(() => setAttachments([]))
    }, [emailId])

    if (attachments.length === 0) return null

    const ask = async (e: FormEvent) => {
        e.preventDefault()
        if (question.trim().length < 2) return
        setAsking(true)
        setError('')
        try {
            setResult(await api.ask(question.trim(), emailId))
        } catch (err) {
            setError(errorMessage(err, 'Something went wrong.'))
        } finally {
            setAsking(false)
        }
    }

    const prefix = `att-${emailId}`
    const label = `Ask about this email and its attachment${attachments.length > 1 ? 's' : ''}`

    return (
        <section className="mt-stack-lg border-t border-outline-variant pt-stack-md flex flex-col gap-4">
            {attachments.map(a => (
                <div
                    key={a.filename}
                    className="bg-surface-container-lowest border border-outline-variant rounded-lg px-4 py-2.5 flex flex-wrap items-center justify-between gap-3"
                >
                    <div className="flex items-center gap-2 min-w-0">
                        <FileText size={20} className="text-error shrink-0" />
                        <span className="font-body-md text-[15px] font-semibold text-on-surface truncate">{a.filename}</span>
                        <span className="font-label-md text-label-md text-secondary tabular-nums shrink-0">
                            {a.pages} page{a.pages === 1 ? '' : 's'}
                            {a.size_bytes > 0 && ` · ${formatBytes(a.size_bytes)}`}
                        </span>
                    </div>
                    {a.searchable && (
                        <span className="inline-flex items-center gap-1 px-2 py-1 rounded bg-emerald-50 text-emerald-800 dark:bg-emerald-400/15 dark:text-emerald-200 font-label-sm text-label-sm">
                            <CheckCircle2 size={12} /> Searchable
                        </span>
                    )}
                </div>
            ))}

            <form onSubmit={ask} className="flex flex-col gap-2">
                <label htmlFor={`${prefix}-q`} className="font-label-md text-label-md font-semibold text-on-surface">{label}</label>
                <div className="flex flex-col sm:flex-row gap-2">
                    <input
                        id={`${prefix}-q`}
                        value={question}
                        onChange={e => setQuestion(e.target.value)}
                        placeholder="e.g. What has to be finalised before Monday?"
                        className="flex-1 min-w-0 h-11 px-4 rounded-lg border border-outline-variant bg-surface-container-lowest font-body-md text-body-md text-on-surface outline-none focus:border-primary focus:ring-1 focus:ring-primary"
                    />
                    <button
                        type="submit"
                        disabled={asking || question.trim().length < 2}
                        className="h-11 px-6 rounded-lg bg-primary text-on-primary font-label-md text-[14px] font-semibold hover:bg-primary-container transition-colors disabled:opacity-50 inline-flex items-center justify-center gap-2"
                    >
                        {asking && <Loader2 size={14} className="animate-spin" />}
                        Ask
                    </button>
                </div>
            </form>

            {error && <p className="font-body-md text-body-md text-error">{error}</p>}

            {result && !asking && (
                <article className="bg-surface-container-lowest border border-outline-variant rounded-lg p-5 flex flex-col gap-4">
                    <header className="flex items-center justify-between gap-4 border-b border-outline-variant pb-3">
                        <span className="font-label-md text-label-md font-bold uppercase tracking-[0.08em] text-primary">Answer</span>
                        {result.found && result.sources.length > 0 && (
                            <span className="font-label-md text-label-md text-secondary">{builtFrom(result.sources)}</span>
                        )}
                    </header>

                    <CitedText text={result.answer} idPrefix={prefix} className="font-body-lg text-body-lg leading-[26px] text-on-surface" />

                    {result.found && result.sources.length > 0 && (
                        <div className="border-t border-outline-variant pt-4 grid grid-cols-1 2xl:grid-cols-2 gap-3">
                            {result.sources.map(s => (
                                <div
                                    key={s.n}
                                    id={`${prefix}-${s.n}`}
                                    className="bg-surface-container-low border border-outline-variant rounded-lg p-3.5 flex items-start gap-2.5 scroll-mt-24"
                                >
                                    <span className="shrink-0 min-w-[26px] h-[26px] px-1.5 rounded-md bg-primary/10 text-primary font-label-md text-label-md font-bold tabular-nums flex items-center justify-center">
                                        {s.n}
                                    </span>
                                    <div className="min-w-0 flex flex-col gap-1">
                                        <span className="font-body-md text-[15px] leading-[22px] font-semibold text-on-surface">{sourceTitle(s)}</span>
                                        <span className="font-body-md text-body-md text-on-surface-variant">
                                            “{excerpt(s.snippet, s.highlights, 70)}”
                                        </span>
                                    </div>
                                </div>
                            ))}
                        </div>
                    )}
                </article>
            )}
        </section>
    )
}
