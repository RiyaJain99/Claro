/**
 * Renders an answer like "It was due on Aug 1 [1]." with each [n] as a
 * small chip that jumps to source n in the list below it.
 */
type Props = { text: string; idPrefix?: string; className?: string }

export default function CitedText({ text, idPrefix = 'src', className }: Props) {
    const parts = text.split(/(\[\d+\])/g)
    return (
        <p className={className}>
            {parts.map((part, i) => {
                const m = part.match(/^\[(\d+)\]$/)
                if (!m) return <span key={i}>{part}</span>
                return (
                    <a
                        key={i}
                        href={`#${idPrefix}-${m[1]}`}
                        aria-label={`Source ${m[1]}`}
                        className="inline-flex items-center justify-center min-w-[22px] h-[22px] px-1 mx-0.5 rounded-sm bg-secondary-container text-on-secondary-container font-mono text-mono-sm no-underline align-[2px]"
                    >
                        {m[1]}
                    </a>
                )
            })}
        </p>
    )
}

/** Wrap each highlight phrase found in `text` in a <mark>. Plain text only, never HTML. */
export function HighlightedText({ text, highlights }: { text: string; highlights: string[] }) {
    if (!highlights.length) return <>{text}</>
    const escaped = highlights.map(h => h.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
    const re = new RegExp(`(${escaped.join('|')})`, 'gi')
    return (
        <>
            {text.split(re).map((part, i) =>
                highlights.some(h => h.toLowerCase() === part.toLowerCase()) ? (
                    <mark key={i} className="bg-warning-container text-on-warning-container rounded-sm px-1">{part}</mark>
                ) : (
                    <span key={i}>{part}</span>
                )
            )}
        </>
    )
}
