import { Fragment, useCallback, useEffect, useState, type ReactNode } from 'react'
import { AlertTriangle, ArrowLeft, Loader2 } from 'lucide-react'
import { api } from '../../api/client'
import type { DraftResponse, Email } from '../../types'
import { errorMessage, senderName, shortDate, sourceTitle } from './utils'

type Props = {
    email: Email
    instructions: string
    onUseDraft: (email: Email, result: DraftResponse) => void
    onBack: () => void
}

const escapeRe = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/** One line of the draft: [n] markers become chips, unsourced phrases get a highlight. */
function DraftLine({ text, unsourced }: { text: string; unsourced: string[] }) {
    const pattern = unsourced.length
        ? new RegExp(`(\\[\\d+\\]|${unsourced.map(escapeRe).join('|')})`, 'gi')
        : /(\[\d+\])/g
    return (
        <>
            {text.split(pattern).map((part, i) => {
                const m = part.match(/^\[(\d+)\]$/)
                if (m) {
                    return (
                        <a
                            key={i}
                            href={`#draft-src-${m[1]}`}
                            aria-label={`Source ${m[1]}`}
                            className="inline-flex items-center justify-center min-w-[20px] h-5 px-1 mx-0.5 rounded bg-primary/10 text-primary font-label-md text-label-md font-bold tabular-nums align-[2px] no-underline hover:bg-primary/20"
                        >
                            {m[1]}
                        </a>
                    )
                }
                if (unsourced.some(u => u.toLowerCase() === part.toLowerCase())) {
                    return (
                        <mark key={i} className="bg-amber-100 text-amber-900 dark:bg-amber-300/25 dark:text-amber-100 font-semibold rounded-sm px-1">
                            {part}
                        </mark>
                    )
                }
                return <Fragment key={i}>{part}</Fragment>
            })}
        </>
    )
}

/** Paragraphs split on blank lines, single newlines kept as line breaks. */
function DraftBody({ text, unsourced }: { text: string; unsourced: string[] }) {
    const paragraphs = text.split(/\n\s*\n/).filter(p => p.trim())
    return (
        <>
            {paragraphs.map((p, i) => {
                const lines = p.split('\n')
                const content: ReactNode[] = []
                lines.forEach((line, j) => {
                    if (j > 0) content.push(<br key={`br-${j}`} />)
                    content.push(<DraftLine key={`l-${j}`} text={line} unsourced={unsourced} />)
                })
                return <p key={i}>{content}</p>
            })}
        </>
    )
}

/**
 * REPLY DRAFT - full-page review of a grounded reply before it goes into
 * the composer: the draft on the left with [n] markers, the emails each fact
 * came from on the right, and any detail with no source flagged to check.
 */
export default function ReplyDraftView({ email, instructions, onUseDraft, onBack }: Props) {
    const [result, setResult] = useState<DraftResponse | null>(null)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState('')

    const fetchDraft = useCallback(
        () => api.generateDraft(email.id, email.subject, email.sender, email.body, instructions) as Promise<DraftResponse>,
        [email, instructions],
    )

    // First draft when the page opens.
    useEffect(() => {
        let alive = true
        fetchDraft()
            .then(r => { if (alive) setResult(r) })
            .catch(e => { if (alive) setError(errorMessage(e, 'Could not write a draft. Please try again.')) })
            .finally(() => { if (alive) setLoading(false) })
        return () => { alive = false }
    }, [fetchDraft])

    const generate = async () => {
        setLoading(true)
        setError('')
        try {
            setResult(await fetchDraft())
        } catch (e) {
            setError(errorMessage(e, 'Could not write a draft. Please try again.'))
        } finally {
            setLoading(false)
        }
    }

    const sources = result?.sources ?? []
    const unsourced = result?.unsourced ?? []
    const cited = result ? (result.reply_draft_cited || result.reply_draft) : ''
    const usedSent = sources.some(s => s.source_type === 'sent')

    return (
        <div className="flex-1 overflow-y-auto bg-background">
            <div className="max-w-[1080px] mx-auto px-margin-desktop py-stack-lg flex flex-col gap-stack-lg">
                {/* Page title */}
                <section className="flex flex-col gap-1.5 border-b border-outline-variant pb-6">
                    <button
                        onClick={onBack}
                        className="self-start inline-flex items-center gap-1.5 font-label-md text-label-md font-semibold text-secondary hover:text-on-surface mb-2"
                    >
                        <ArrowLeft size={14} /> Back to email
                    </button>
                    <h1 className="font-headline-md text-[32px] leading-10 font-semibold tracking-[-0.02em] text-on-surface">Reply draft</h1>
                    <p className="font-body-lg text-body-lg text-on-surface-variant">
                        To {senderName(email.sender)} · {email.subject}
                    </p>
                </section>

                <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
                    {/* Draft */}
                    <section className="lg:col-span-7">
                        <article className="bg-surface-container-lowest border border-outline-variant rounded-lg p-6 flex flex-col gap-6">
                            <header className="flex items-center justify-between gap-4 border-b border-outline-variant pb-3">
                                <span className="font-label-md text-label-md font-bold uppercase tracking-[0.08em] text-primary">Generated reply</span>
                                {result && !loading && (
                                    <span className="font-label-md text-label-md text-secondary tabular-nums">
                                        {sources.length} citation{sources.length === 1 ? '' : 's'}
                                        {unsourced.length > 0 && ` · ${unsourced.length} unverified`}
                                    </span>
                                )}
                            </header>

                            {loading ? (
                                <div className="bg-surface-container-low border border-outline-variant rounded-lg p-6 flex flex-col gap-3">
                                    <div className="h-4 w-24 rounded skeleton-shimmer" />
                                    <div className="h-4 w-full rounded skeleton-shimmer" />
                                    <div className="h-4 w-5/6 rounded skeleton-shimmer" />
                                    <div className="h-4 w-2/3 rounded skeleton-shimmer" />
                                </div>
                            ) : error ? (
                                <p className="font-body-md text-body-md text-error">{error}</p>
                            ) : (
                                <div className="bg-surface-container-low border border-outline-variant rounded-lg p-6 flex flex-col gap-4 font-body-lg text-body-lg leading-[26px] text-on-surface">
                                    <DraftBody text={cited} unsourced={unsourced} />
                                </div>
                            )}

                            <footer className="flex flex-wrap items-center justify-between gap-4 pt-3 border-t border-outline-variant">
                                <div className="flex flex-wrap items-center gap-2">
                                    <button
                                        onClick={() => result && onUseDraft(email, result)}
                                        disabled={!result || loading}
                                        className="h-10 px-4 rounded-lg bg-primary text-on-primary font-label-md text-[14px] font-semibold hover:bg-primary-container transition-colors disabled:opacity-50"
                                    >
                                        Use this draft
                                    </button>
                                    <button
                                        onClick={generate}
                                        disabled={loading}
                                        className="h-10 px-4 rounded-lg border border-outline-variant bg-surface-container-lowest text-on-surface font-label-md text-[14px] font-semibold hover:bg-surface-container-low transition-colors disabled:opacity-50 inline-flex items-center gap-2"
                                    >
                                        {loading && result && <Loader2 size={14} className="animate-spin" />}
                                        Regenerate
                                    </button>
                                </div>
                                {result && !loading && usedSent && (
                                    <span className="font-body-md text-body-md text-on-surface-variant">
                                        Written in your style, learned from your sent replies
                                    </span>
                                )}
                            </footer>
                        </article>
                    </section>

                    {/* Where it came from */}
                    <aside className="lg:col-span-5 flex flex-col gap-4">
                        <div className="border-b border-outline-variant pb-1.5">
                            <h2 className="font-headline-sm text-[15px] leading-[22px] font-semibold text-on-surface">Based on your emails</h2>
                        </div>

                        {loading ? (
                            <div className="h-28 rounded-lg skeleton-shimmer" />
                        ) : result && (
                            <div className="bg-surface-container-lowest border border-outline-variant rounded-lg p-4 flex flex-col gap-4">
                                {sources.length === 0 && (
                                    <p className="font-body-md text-body-md text-on-surface-variant">
                                        No related emails were found, so this draft only uses the email you're replying to.
                                    </p>
                                )}
                                {sources.map((s, i) => (
                                    <div
                                        key={s.n}
                                        id={`draft-src-${s.n}`}
                                        className={`flex items-start gap-2.5 scroll-mt-24 ${i < sources.length - 1 || unsourced.length ? 'pb-4 border-b border-outline-variant' : ''}`}
                                    >
                                        <span className="shrink-0 min-w-[26px] h-[26px] px-1.5 rounded-md bg-primary/10 text-primary font-label-md text-label-md font-bold tabular-nums flex items-center justify-center">
                                            {s.n}
                                        </span>
                                        <div className="min-w-0 flex flex-col gap-0.5">
                                            <span className="font-body-md text-[15px] leading-[22px] font-semibold text-on-surface break-words">
                                                {sourceTitle(s)}{s.date ? `, ${shortDate(s.date)}` : ''}
                                            </span>
                                            <span className="font-body-md text-body-md text-on-surface-variant break-words">{s.subject}</span>
                                        </div>
                                    </div>
                                ))}

                                {unsourced.length > 0 && (
                                    <div className="bg-amber-50 text-amber-900 dark:bg-amber-300/15 dark:text-amber-100 rounded-lg p-4 flex items-start gap-2.5">
                                        <AlertTriangle size={18} className="shrink-0 mt-0.5" />
                                        <div className="flex flex-col gap-1">
                                            <span className="font-label-md text-label-md font-bold">Verify before sending</span>
                                            <p className="font-body-md text-body-md">
                                                Highlighted text ({unsourced.map(u => `“${u}”`).join(', ')}) has no source in your
                                                inbox, so check it before sending.
                                            </p>
                                        </div>
                                    </div>
                                )}
                            </div>
                        )}
                    </aside>
                </div>
            </div>
        </div>
    )
}
