const BASE = '';

export type AuthStatus = {
    authenticated: boolean
    mode: 'demo' | 'gmail' | null
    email: string | null
    gmail_login: boolean
}

export type AiHealth = { ok: boolean; model: string; error: string | null }

/** Error with the HTTP status and the server's message (FastAPI's `detail`). */
export class ApiError extends Error {
    status: number
    code?: string
    constructor(status: number, message: string, code?: string) {
        super(message)
        this.status = status
        this.code = code
    }
}

async function req<T>(path: string, opts?: RequestInit): Promise<T> {
    const res = await fetch(`${BASE}${path}`, {
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        ...opts,
    });
    if (!res.ok) {
        const text = await res.text()
        let detail = text
        let code: string | undefined
        try {
            const data = JSON.parse(text)
            detail = typeof data.detail === 'string' ? data.detail : text
            code = data.code
        } catch { /* not JSON */ }
        if (res.status === 401 && !path.startsWith('/auth/')) {
            // Signed out or Google access expired: let the app return to the sign-in page.
            window.dispatchEvent(new CustomEvent('claro:signed-out', { detail: { code, message: detail } }))
        }
        throw new ApiError(res.status, detail || `Request failed (${res.status})`, code)
    }
    return res.json();
}

export const api = {
    getAuthStatus: () => req<AuthStatus>('/auth/status'),
    logout: () => req('/auth/logout', { method: 'POST' }),
    deleteAccount: () => req('/auth/delete-account', { method: 'POST' }),
    aiHealth: () => req<AiHealth>('/health/ai'),
    getEmails: (limit = 20, refresh = false) =>
        req<any[]>(`/emails?max_results=${limit}${refresh ? '&refresh=true' : ''}`),
    bulkClassify: (limit = 10) =>
        req<{ classified: number; results: Record<string, unknown> }>(`/emails/bulk-classify?limit=${limit}`, {
            method: 'POST',
        }),
    classifyEmail: (id: string, subject: string, sender: string, snippet: string, body: string) =>
        req(`/emails/classify`, {
            method: 'POST',
            body: JSON.stringify({ email_id: id, subject, sender, snippet, body }),
        }),
    // auto=true: the draft may be sent without review, so the server writes it from this email alone.
    generateDraft: (id: string, subject: string, sender: string, body: string, instructions?: string, auto = false) =>
        req(`/emails/draft-reply`, {
            method: 'POST',
            body: JSON.stringify({ email_id: id, subject, sender, body, instructions, auto }),
        }),
    getDrafts: (id: string) => req(`/emails/drafts/${id}`),
    getEmail: (id: string) => req<import('../types').Email>(`/emails/item/${encodeURIComponent(id)}`),
    getAnalytics: () => req<import('../types').Analytics>('/emails/analytics'),
    createGmailDraft: (toEmail: string, subject: string, bodyText: string, threadId?: string) =>
        req<{ status: string; draft_id: string }>('/emails/create-draft', {
            method: 'POST',
            body: JSON.stringify({ to_email: toEmail, subject, body_text: bodyText, thread_id: threadId }),
        }),
    sendReply: (toEmail: string, subject: string, bodyText: string, threadId?: string, auto = false) =>
        req<{ status: string; message_id: string }>('/emails/send', {
            method: 'POST',
            body: JSON.stringify({ to_email: toEmail, subject, body_text: bodyText, thread_id: threadId, auto }),
        }),
    submitFeedback: (
        emailId: string,
        subject: string,
        sender: string,
        snippet: string,
        originalCategory: string,
        correctedCategory: string,
        originalPriority?: string,
        correctedPriority?: string,
    ) =>
        req('/emails/feedback', {
            method: 'POST',
            body: JSON.stringify({
                email_id: emailId,
                subject,
                sender,
                snippet,
                original_category: originalCategory,
                corrected_category: correctedCategory,
                original_priority: originalPriority || '',
                corrected_priority: correctedPriority || '',
            }),
        }),
    getFeedbackStats: () => req<{ total_corrections: number }>('/emails/feedback/stats'),

    // RAG: search and answers over the mailbox
    ragStatus: () => req<import('../types').RagStatus>('/rag/status'),
    ragSync: (maxInbox = 100, maxSent = 50) =>
        req<{ mode: string; inbox_emails: number; sent_emails: number; attachments: number; chunks: number }>(
            `/rag/sync?max_inbox=${maxInbox}&max_sent=${maxSent}`, { method: 'POST' }),
    ask: (question: string, emailId?: string) =>
        req<import('../types').AskResponse>('/rag/ask', {
            method: 'POST',
            body: JSON.stringify({ question, email_id: emailId }),
        }),
    getAttachments: (emailId: string) => req<import('../types').AttachmentInfo[]>(`/rag/attachments/${encodeURIComponent(emailId)}`),
    runEval: (withAnswers = true) =>
        req<import('../types').EvalResults>(`/rag/eval/run?with_answers=${withAnswers}`, { method: 'POST' }),
    latestEval: () => req<Partial<import('../types').EvalResults>>('/rag/eval/latest'),
};
