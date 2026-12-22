import { AlertTriangle } from 'lucide-react'
import type { RagSource } from '../../types'
import { sourceLabel } from './utils'

type Props = {
    draft: string
    sources: RagSource[]
    unsourced: string[]
}

/**
 * Shown under a reply draft: which of the user's emails the draft reused,
 * and which concrete details have no source and should be checked before
 * sending. Flags disappear once the user edits that phrase out.
 */
export default function DraftSources({ draft, sources, unsourced }: Props) {
    const stillPresent = unsourced.filter(u => draft.toLowerCase().includes(u.toLowerCase()))
    if (sources.length === 0 && stillPresent.length === 0) return null

    return (
        <div className="flex flex-col gap-1.5 font-label-md text-label-md leading-5">
            {sources.length > 0 && (
                <>
                    <span className="font-semibold text-on-surface">Based on your emails</span>
                    {sources.map(s => (
                        <span key={s.n} className="text-secondary">
                            <b className="text-primary">[{s.n}]</b> {sourceLabel(s)}
                            {s.date ? ` · ${s.date.replace(/^\w{3},\s/, '').replace(/\s\d{2}:\d{2}:\d{2}.*$/, '')}` : ''}
                        </span>
                    ))}
                </>
            )}
            {stillPresent.map(u => (
                <span key={u} className="flex items-start gap-1.5 text-[#854D0E] dark:text-amber-300">
                    <AlertTriangle size={13} className="mt-0.5 shrink-0" />
                    <span>
                        <mark className="bg-amber-200/80 dark:bg-amber-300/30 text-inherit rounded-sm px-0.5">{u}</mark>{' '}
                        has no source in your inbox. Check it before sending.
                    </span>
                </span>
            ))}
        </div>
    )
}
