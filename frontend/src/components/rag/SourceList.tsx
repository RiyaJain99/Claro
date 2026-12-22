import { ArrowRight, FileText, Send } from 'lucide-react'
import type { RagSource } from '../../types'
import { HighlightedText } from './CitedText'
import { excerpt, shortDate, sourceLabel } from './utils'

type Props = {
    sources: RagSource[]
    onOpenEmail?: (emailId: string) => void
    idPrefix?: string
}

/**
 * The numbered source cards under an answer. Each card shows who sent it,
 * when, the subject (or "file.pdf, page N"), and the part of the email the
 * answer used, with the quoted facts highlighted. Inbox emails open on click.
 */
export default function SourceList({ sources, onOpenEmail, idPrefix = 'src' }: Props) {
    return (
        <div className="flex flex-col gap-3">
            {sources.map(s => {
                const canOpen = !!onOpenEmail && s.source_type !== 'sent'
                const body = (
                    <div className="flex items-start gap-4">
                        <span className="shrink-0 min-w-[26px] h-[26px] px-1.5 rounded-md bg-primary/10 text-primary font-label-md text-label-md font-bold tabular-nums flex items-center justify-center">
                            {s.n}
                        </span>
                        <div className="flex-1 min-w-0 flex flex-col gap-1">
                            <div className="flex items-baseline justify-between gap-4 font-label-md text-label-md text-secondary">
                                <span className="truncate">{s.sender}</span>
                                <span className="shrink-0 tabular-nums">{shortDate(s.date)}</span>
                            </div>
                            <h4 className="font-body-md text-[15px] leading-[22px] font-semibold text-on-surface flex items-center gap-1.5 min-w-0">
                                {s.source_type === 'attachment' && <FileText size={15} className="text-error shrink-0" />}
                                {s.source_type === 'sent' && <Send size={14} className="text-primary shrink-0" />}
                                <span className="truncate">{sourceLabel(s)}</span>
                            </h4>
                            <p className="font-body-md text-body-md leading-[22px] text-on-surface-variant">
                                <HighlightedText text={excerpt(s.snippet, s.highlights)} highlights={s.highlights} />
                            </p>
                            {canOpen && (
                                <span className="mt-1 inline-flex items-center gap-1 font-label-md text-label-md font-semibold text-primary">
                                    Open email <ArrowRight size={14} />
                                </span>
                            )}
                        </div>
                    </div>
                )
                const cardClass = 'block w-full text-left bg-surface-container-lowest border border-outline-variant rounded-lg p-4 scroll-mt-24'
                return canOpen ? (
                    <button
                        key={`${s.n}-${s.email_id}`}
                        id={`${idPrefix}-${s.n}`}
                        type="button"
                        onClick={() => onOpenEmail!(s.email_id)}
                        className={`${cardClass} transition-colors hover:border-primary hover:bg-surface-container-low`}
                    >
                        {body}
                    </button>
                ) : (
                    <div key={`${s.n}-${s.email_id}`} id={`${idPrefix}-${s.n}`} className={cardClass}>
                        {body}
                    </div>
                )
            })}
        </div>
    )
}
