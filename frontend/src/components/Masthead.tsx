import { useEffect, useRef, useState } from 'react'
import { Bell, LogOut, MailCheck, Moon, PenSquare, Sparkles, Sun, Trash2, User, Zap } from 'lucide-react'

export type View = 'inbox' | 'priority' | 'analytics' | 'drafts' | 'ask' | 'quality' | 'reply'

type Props = {
    view: View
    setView: (v: View) => void
    onCompose: () => void
    onLogout: () => void
    onDeleteAccount?: () => void
    accountLabel: string
    draftsCount: number
    correctionsCount: number
    autoSendEnabled: boolean
    onToggleAutoSend: () => void
    unclassifiedCount: number
    onClassifyUnclassified: () => void
    classifying: boolean
    onToggleTheme: () => void
    theme: 'light' | 'dark'
}

const NAV: { key: View; label: string }[] = [
    { key: 'inbox', label: 'Inbox' },
    { key: 'ask', label: 'Ask Inbox' },
    { key: 'analytics', label: 'Analytics' },
    { key: 'quality', label: 'Retrieval Quality' },
    { key: 'drafts', label: 'Drafts' },
]

const iconButton = 'p-2 rounded text-on-surface-variant hover:text-on-surface hover:bg-surface-container-low transition-colors duration-state-change'

/**
 * The shared editorial masthead: logo, the workspace views as one pill
 * group, and account actions on the right (compose, theme, classify,
 * and a menu with auto-send and log out).
 */
export default function Masthead(props: Props) {
    const { view, setView, onCompose, onLogout, onDeleteAccount, accountLabel, draftsCount, correctionsCount,
        autoSendEnabled, onToggleAutoSend, unclassifiedCount, onClassifyUnclassified, classifying, onToggleTheme,
        theme } = props
    const [menuOpen, setMenuOpen] = useState(false)
    const menuRef = useRef<HTMLDivElement>(null)

    useEffect(() => {
        if (!menuOpen) return
        const close = (e: MouseEvent) => {
            if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false)
        }
        document.addEventListener('mousedown', close)
        return () => document.removeEventListener('mousedown', close)
    }, [menuOpen])

    return (
        <header className="bg-surface-container-lowest border-b border-outline-variant shrink-0 relative z-20">
            <div className="px-6 py-3 flex flex-wrap items-center justify-between gap-4">
                {/* Logo */}
                <button onClick={() => setView('inbox')} className="flex items-center gap-2 text-left">
                    <span className="w-8 h-8 rounded-md bg-primary text-on-primary flex items-center justify-center shrink-0">
                        <MailCheck size={17} />
                    </span>
                    <span className="flex flex-col">
                        <span className="font-headline text-title-lg text-on-surface">Claro AI</span>
                        <span className="font-mono text-mono-sm text-on-surface-variant">Priority Assistant</span>
                    </span>
                </button>

                {/* Views */}
                <nav aria-label="Workspace views" className="flex flex-wrap items-center gap-1 bg-surface-container-low p-1 rounded-lg border border-outline-variant">
                    {NAV.map(({ key, label }) => {
                        const active = view === key || (key === 'inbox' && (view === 'priority' || view === 'reply'))
                        return (
                            <button
                                key={key}
                                onClick={() => setView(key)}
                                aria-current={active ? 'page' : undefined}
                                className={`inline-flex items-center gap-1.5 px-4 py-1 rounded-md font-label text-label-md transition-colors duration-state-change ${
                                    active
                                        ? 'bg-primary text-on-primary'
                                        : 'text-on-surface-variant hover:text-on-surface hover:bg-surface-container-lowest'
                                }`}
                            >
                                {label}
                                {key === 'ask' && (
                                    <span className="px-1 rounded-sm bg-primary-container text-on-primary-container font-mono text-mono-sm">NEW</span>
                                )}
                                {key === 'drafts' && draftsCount > 0 && (
                                    <span className="px-1 rounded-sm bg-primary-container text-on-primary-container font-mono text-mono-sm tabular-nums">{draftsCount}</span>
                                )}
                            </button>
                        )
                    })}
                </nav>

                {/* Actions */}
                <div className="flex items-center gap-1">
                    <span className="hidden 2xl:flex items-center gap-2 mr-3 font-mono text-mono-sm text-on-surface-variant">
                        <span className="w-2 h-2 rounded-full bg-success" aria-hidden="true" />
                        LOCAL INDEX · SQLITE
                    </span>
                    <button
                        onClick={onCompose}
                        className="inline-flex items-center gap-2 px-4 py-2 mr-1 rounded-md bg-primary text-on-primary font-label text-label-lg hover:bg-primary-container transition-colors duration-state-change"
                    >
                        <PenSquare size={15} />
                        Compose
                    </button>
                    <button onClick={onToggleTheme} className={iconButton} aria-label="Toggle theme">
                        {theme === 'dark' ? <Moon size={18} /> : <Sun size={18} />}
                    </button>
                    <button
                        onClick={onClassifyUnclassified}
                        disabled={unclassifiedCount === 0 || classifying}
                        className={`${iconButton} relative disabled:opacity-40 disabled:hover:bg-transparent`}
                        title={unclassifiedCount > 0 ? `${unclassifiedCount} unclassified: click to classify` : 'All caught up'}
                    >
                        <Bell size={18} className={classifying ? 'animate-pulse' : ''} />
                        {unclassifiedCount > 0 && <span className="absolute top-1.5 right-1.5 w-2 h-2 bg-error rounded-full" />}
                    </button>

                    <div ref={menuRef} className="relative">
                        <button
                            onClick={() => setMenuOpen(o => !o)}
                            aria-haspopup="menu"
                            aria-expanded={menuOpen}
                            aria-label="Account"
                            className="ml-1 w-9 h-9 rounded-full bg-secondary-container text-on-secondary-container flex items-center justify-center hover:ring-2 hover:ring-outline-variant transition"
                        >
                            <User size={16} />
                        </button>
                        {menuOpen && (
                            <div role="menu" className="absolute right-0 mt-2 w-72 bg-surface-container-lowest border border-outline-variant rounded-lg shadow-lg p-2 flex flex-col gap-1">
                                <div className="px-3 pt-1 pb-2 border-b border-outline-variant mb-1">
                                    <p className="font-label text-label-md text-on-surface-variant">Signed in as</p>
                                    <p className="font-mono text-mono-md text-on-surface truncate">{accountLabel}</p>
                                </div>
                                <button
                                    onClick={onToggleAutoSend}
                                    title={autoSendEnabled
                                        ? 'Auto-send is ON: flagged replies send immediately with no review'
                                        : 'Auto-send is off: replies are drafted for your review'}
                                    className="w-full flex items-center gap-2 px-3 py-2 rounded-md hover:bg-surface-container-low transition-colors"
                                >
                                    <Zap size={15} className={autoSendEnabled ? 'text-primary' : 'text-on-surface-variant'} />
                                    <span className="font-label text-label-lg text-on-surface flex-1 text-left">Auto-send replies</span>
                                    <span className={`relative inline-flex h-5 w-9 items-center rounded-full transition-colors shrink-0 ${autoSendEnabled ? 'bg-primary' : 'bg-surface-container-high'}`}>
                                        <span className={`inline-block h-4 w-4 transform rounded-full bg-surface-container-lowest shadow-sm transition-transform ${autoSendEnabled ? 'translate-x-4' : 'translate-x-0.5'}`} />
                                    </span>
                                </button>
                                {autoSendEnabled && (
                                    <p className="px-3 pb-1 font-body text-body-md text-on-surface-variant">
                                        Replies send without review, but only to people you've emailed before,
                                        never to spam or promotions, and without using your other emails.
                                    </p>
                                )}
                                {correctionsCount > 0 && (
                                    <div className="flex items-center gap-2 px-3 py-2 font-mono text-mono-sm text-on-surface-variant">
                                        <Sparkles size={14} className="text-primary" />
                                        {correctionsCount} corrections learned
                                    </div>
                                )}
                                <div className="border-t border-outline-variant my-1" />
                                {onDeleteAccount && (
                                    <button
                                        onClick={onDeleteAccount}
                                        className="w-full flex items-center gap-2 px-3 py-2 rounded-md text-error hover:bg-error-container hover:text-on-error-container transition-colors font-label text-label-lg"
                                    >
                                        <Trash2 size={15} />
                                        Delete my data
                                    </button>
                                )}
                                <button
                                    onClick={onLogout}
                                    className="w-full flex items-center gap-2 px-3 py-2 rounded-md text-on-surface-variant hover:bg-error-container hover:text-on-error-container transition-colors font-label text-label-lg"
                                >
                                    <LogOut size={15} />
                                    Log out
                                </button>
                            </div>
                        )}
                    </div>
                </div>
            </div>
        </header>
    )
}
