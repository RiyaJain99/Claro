import { useEffect, useState } from 'react'
import { Loader2, Play } from 'lucide-react'
import { api } from '../../api/client'
import type { EvalResults, EvalRow, RagStatus } from '../../types'
import { errorMessage } from './utils'

type Filter = 'all' | 'found' | 'missed'

function resultBadge(r: EvalRow): { label: string; good: boolean } {
    if (r.kind === 'answerable') {
        if (!r.rank) return { label: 'Missed', good: false }
        if (r.answer_correct === false) return { label: `Found, #${r.rank}, answer off`, good: false }
        return { label: `Found, #${r.rank}`, good: true }
    }
    if (r.passed === undefined || r.passed === null) return { label: 'Not run', good: true }
    return r.passed ? { label: 'Said not found', good: true } : { label: 'Guessed', good: false }
}

const pct = (v: number | null | undefined) => (v === null || v === undefined ? '–' : `${Math.round(v * 100)}%`)

function runDate(iso?: string) {
    if (!iso) return ''
    const d = new Date(iso)
    return isNaN(d.getTime()) ? '' : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

/**
 * RETRIEVAL QUALITY - results of the fixed test question set.
 * "Found in top 5" is the core retrieval metric: for each question with a
 * known answer email, was that email among the 5 best search results?
 * Each miss shows what search found instead, so the failure can be read.
 */
export default function QualityView({ onOpenEmail }: { onOpenEmail: (emailId: string) => void }) {
    const [results, setResults] = useState<Partial<EvalResults> | null>(null)
    const [status, setStatus] = useState<RagStatus | null>(null)
    const [running, setRunning] = useState(false)
    const [error, setError] = useState('')
    const [filter, setFilter] = useState<Filter>('all')

    useEffect(() => {
        api.latestEval().then(r => setResults(r && r.questions ? r : null)).catch(() => setResults(null))
        api.ragStatus().then(setStatus).catch(() => setStatus(null))
    }, [])

    // With an LLM key the run also checks the answers; without one it tests search only.
    const withAnswers = !!status?.llm_available

    const run = async () => {
        setRunning(true)
        setError('')
        try {
            setResults(await api.runEval(withAnswers))
            setFilter('all')
        } catch (e) {
            const msg = errorMessage(e, 'The test run failed.')
            setError(msg.includes('Nothing indexed')
                ? 'Nothing is indexed yet. Open Ask Inbox and click "Sync for search" first.'
                : msg)
        } finally {
            setRunning(false)
        }
    }

    const nfText = results?.not_found_correct === null || results?.not_found_correct === undefined
        ? '–'
        : `${results.not_found_correct}/${results.not_found_total}`

    const tiles = [
        { label: 'Found in top 5', value: pct(results?.hit_rate_at_5), strong: true },
        { label: 'Correct answers', value: pct(results?.answer_accuracy) },
        { label: 'Questions tested', value: results?.questions ?? '–' },
        { label: 'Said “not found” correctly', value: nfText },
    ]

    const rows = (results?.rows ?? []).map(r => ({ row: r, ...resultBadge(r) }))
    const counts = { all: rows.length, found: rows.filter(r => r.good).length, missed: rows.filter(r => !r.good).length }
    const shown = rows.filter(r => filter === 'all' || (filter === 'found' ? r.good : !r.good))
    const setName = results?.question_set === 'questions.json' ? 'your question set' : 'the demo question set'
    const embedder = results?.embedder ?? status?.embedder

    return (
        <div className="flex-1 overflow-y-auto bg-background">
            <div className="max-w-[1000px] mx-auto px-margin-desktop py-stack-lg flex flex-col gap-stack-lg">
                {/* Page title */}
                <section className="flex flex-wrap items-end justify-between gap-4 border-b border-outline-variant pb-6">
                    <div className="flex flex-col gap-1.5">
                        <h1 className="font-headline-md text-[32px] leading-10 font-semibold tracking-[-0.02em] text-on-surface">Retrieval quality</h1>
                        <p className="font-body-lg text-body-lg text-on-surface-variant">
                            {results?.created_at
                                ? `Last test run on ${setName} · ${runDate(results.created_at)}`
                                : 'Run the test set to measure how well Claro finds and answers from your emails.'}
                        </p>
                    </div>
                    <button
                        onClick={run}
                        disabled={running}
                        className="inline-flex items-center gap-2 h-10 px-4 rounded-lg border border-outline-variant bg-surface-container-lowest text-on-surface font-label-md text-[14px] font-semibold hover:bg-surface-container-low transition-colors disabled:opacity-50"
                    >
                        {running ? <Loader2 size={16} className="animate-spin text-primary" /> : <Play size={16} className="text-primary" />}
                        {running ? 'Running…' : 'Run test set'}
                    </button>
                </section>

                {running && (
                    <p className="font-body-md text-body-md text-secondary -mt-4">
                        {withAnswers ? 'Asking every test question… this takes about a minute.' : 'Searching for every test question…'}
                    </p>
                )}
                {error && <p className="font-body-md text-body-md text-error -mt-4">{error}</p>}

                {/* Metrics */}
                <section aria-label="Test results summary" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 items-stretch">
                    {tiles.map(t => (
                        <article
                            key={t.label}
                            className={`h-full rounded-lg p-6 flex flex-col justify-between gap-2 ${t.strong ? 'bg-primary text-on-primary' : 'bg-surface-container-lowest border border-outline-variant'}`}
                        >
                            <span className={`font-headline-md text-[36px] leading-[44px] font-semibold tracking-[-0.02em] tabular-nums ${t.strong ? '' : 'text-on-surface'}`}>
                                {t.value}
                            </span>
                            <span className={`font-label-md text-label-md font-semibold ${t.strong ? 'opacity-90' : 'text-secondary'}`}>{t.label}</span>
                        </article>
                    ))}
                </section>

                {embedder && (
                    <p className="font-label-md text-label-md text-secondary -mt-4">
                        Embeddings: {embedder} · Reranker: {(results?.reranker ?? status?.reranker) || 'off'}
                        {results?.answers_by ? ` · Answers: ${results.answers_by}` : ''}
                        {typeof results?.mrr === 'number' ? ` · MRR ${results.mrr.toFixed(2)}` : ''}
                    </p>
                )}
                {embedder === 'hashing-fallback' && (
                    <p className="font-body-md text-body-md text-on-surface-variant bg-surface-container-low border border-outline-variant rounded-lg px-4 py-3 -mt-2">
                        The embedding model couldn't be downloaded, so search is using the simple offline fallback.
                        These numbers don't reflect the real model.
                    </p>
                )}

                {/* Questions */}
                {rows.length > 0 && (
                    <section className="flex flex-col gap-4">
                        <div className="flex flex-wrap items-center justify-between gap-4">
                            <h2 className="font-headline-sm text-headline-sm text-on-surface">Test questions</h2>
                            <div role="tablist" aria-label="Filter test results" className="flex items-center gap-1 bg-surface-container-low p-1 rounded-lg border border-outline-variant">
                                {(['all', 'found', 'missed'] as Filter[]).map(f => (
                                    <button
                                        key={f}
                                        role="tab"
                                        aria-selected={filter === f}
                                        onClick={() => setFilter(f)}
                                        className={`px-4 py-1 rounded-md font-label-md text-label-md font-semibold transition-colors ${filter === f ? 'bg-primary text-on-primary' : 'text-secondary hover:text-on-surface'}`}
                                    >
                                        {f === 'all' ? 'All' : f === 'found' ? 'Found' : 'Missed'} ({counts[f]})
                                    </button>
                                ))}
                            </div>
                        </div>

                        <div className="w-full bg-surface-container-lowest border border-outline-variant rounded-lg overflow-x-auto">
                            <table className="w-full text-left border-collapse font-body-md text-body-md">
                                <thead className="bg-surface-container-low border-b border-outline-variant">
                                    <tr>
                                        <th scope="col" className="w-[46%] px-4 py-2.5 font-label-md text-label-md font-semibold text-secondary">Question</th>
                                        <th scope="col" className="w-[32%] px-4 py-2.5 font-label-md text-label-md font-semibold text-secondary">Should find</th>
                                        <th scope="col" className="w-[22%] px-4 py-2.5 font-label-md text-label-md font-semibold text-secondary text-right">Result</th>
                                    </tr>
                                </thead>
                                <tbody className="divide-y divide-outline-variant">
                                    {shown.map(({ row: r, label, good }, i) => (
                                        <tr key={`${filter}-${i}`} className="align-top hover:bg-surface-container-low transition-colors">
                                            <td className="px-4 py-3.5 text-on-surface">
                                                <div>{r.question}</div>
                                                {r.kind === 'answerable' && !r.rank && r.retrieved.length > 0 && (
                                                    <div className="mt-1.5 font-label-md text-label-md text-secondary leading-5">
                                                        Found instead:{' '}
                                                        {r.retrieved.slice(0, 3).map((subject, k) => {
                                                            const id = r.retrieved_ids?.[k]
                                                            return (
                                                                <span key={k}>
                                                                    {k > 0 && ' · '}
                                                                    {id ? (
                                                                        <button onClick={() => onOpenEmail(id)} className="text-primary font-semibold hover:underline">
                                                                            {subject || id}
                                                                        </button>
                                                                    ) : subject}
                                                                </span>
                                                            )
                                                        })}
                                                    </div>
                                                )}
                                                {r.kind === 'not_found' && r.passed === false && r.answer && (
                                                    <div className="mt-1.5 font-label-md text-label-md text-secondary leading-5">
                                                        It answered: “{r.answer.length > 140 ? `${r.answer.slice(0, 140)}…` : r.answer}”
                                                    </div>
                                                )}
                                            </td>
                                            <td className="px-4 py-3.5 text-on-surface-variant">
                                                {r.kind === 'answerable' ? r.expected : 'Nothing (not in inbox)'}
                                            </td>
                                            <td className="px-4 py-3.5 text-right">
                                                <span className={`inline-flex items-center px-2 py-1 rounded font-label-sm text-label-sm tabular-nums ${good ? 'bg-emerald-50 text-emerald-800 dark:bg-emerald-400/15 dark:text-emerald-200' : 'bg-error-container text-on-error-container'}`}>
                                                    {label}
                                                </span>
                                            </td>
                                        </tr>
                                    ))}
                                    {shown.length === 0 && (
                                        <tr>
                                            <td colSpan={3} className="px-4 py-6 text-center text-secondary">Nothing here.</td>
                                        </tr>
                                    )}
                                </tbody>
                            </table>
                        </div>

                        <p className="font-body-md text-body-md text-on-surface-variant">
                            Each metric comes from your own test run. A miss shows what was found instead, so you can see why.{' '}
                            {results?.question_set === 'questions.json'
                                ? 'Questions come from backend/eval/questions.json.'
                                : 'For your own inbox, add backend/eval/questions.json with questions whose answers you know.'}
                        </p>
                    </section>
                )}
            </div>
        </div>
    )
}
