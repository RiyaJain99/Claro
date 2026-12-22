import type { RagSource } from '../../types'

/** Short label for a cited source: subject, "Your email: ...", or "file.pdf, page N". */
export function sourceLabel(s: RagSource) {
    if (s.source_type === 'attachment') return `${s.attachment}, page ${s.page}`
    if (s.source_type === 'sent') return `Your email: ${s.subject}`
    return s.subject
}

/** Where a source came from, as a person would say it: "Email from Sarah Chen", "Your email to david@…". */
export function sourceTitle(s: RagSource) {
    if (s.source_type === 'attachment') return `${s.attachment}, page ${s.page}`
    if (s.source_type === 'sent') return `Your email to ${s.sender.replace(/^You, to\s*/, '')}`
    return `Email from ${senderName(s.sender)}`
}

/** "Sarah Chen <sarah@x.com>" -> "Sarah Chen"; "billing@cloudservices.io" -> "Billing". */
export function senderName(sender: string) {
    const named = sender.match(/^\s*"?([^"<]+?)"?\s*</)
    if (named) return named[1].trim()
    const local = (sender.match(/([^\s<@]+)@/) || [])[1]
    if (!local) return sender.trim()
    return local
        .split(/[._-]+/)
        .filter(Boolean)
        .map(w => w[0].toUpperCase() + w.slice(1))
        .join(' ')
}

/** "Thu, 06 Aug 2026 14:10:00 +0000" -> "Aug 6" (year added when it isn't this year). */
export function shortDate(date: string) {
    const d = new Date(date)
    if (!date || isNaN(d.getTime())) return date.replace(/\s\d{2}:\d{2}:\d{2}.*$/, '')
    const sameYear = d.getFullYear() === new Date().getFullYear()
    return d.toLocaleDateString('en-US', sameYear
        ? { month: 'short', day: 'numeric' }
        : { month: 'short', day: 'numeric', year: 'numeric' })
}

export function formatBytes(n: number) {
    if (!n) return ''
    if (n < 1024) return `${n} B`
    if (n < 1024 * 1024) return `${Math.round(n / 1024)} KB`
    return `${(n / (1024 * 1024)).toFixed(1)} MB`
}

/**
 * The part of a source worth showing: a window around the first highlighted
 * fact (or the start), cut at word boundaries, with … where text was cut.
 */
export function excerpt(text: string, highlights: string[], radius = 140) {
    const clean = text.replace(/\s+/g, ' ').trim()
    const lower = clean.toLowerCase()
    const hit = highlights.map(h => lower.indexOf(h.toLowerCase())).filter(i => i >= 0).sort((a, b) => a - b)[0]
    const centre = hit ?? 0
    let start = Math.max(0, centre - radius)
    let end = Math.min(clean.length, centre + radius)
    if (start > 0) start = clean.indexOf(' ', start) + 1
    if (end < clean.length) end = Math.max(clean.lastIndexOf(' ', end), centre + 1)
    return `${start > 0 ? '…' : ''}${clean.slice(start, end).trim()}${end < clean.length ? '…' : ''}`
}

/** "Based on 1 email & 1 PDF" */
export function basedOn(sources: RagSource[]) {
    const pdfs = sources.filter(s => s.source_type === 'attachment').length
    const emails = sources.length - pdfs
    const part = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`
    const bits = [emails && part(emails, 'email'), pdfs && part(pdfs, 'PDF')].filter(Boolean)
    return bits.length ? `Based on ${bits.join(' & ')}` : ''
}

export function errorMessage(e: unknown, fallback: string) {
    return e instanceof Error && e.message ? e.message : fallback
}
