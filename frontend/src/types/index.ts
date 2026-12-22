export interface Classification {
    category: string;
    priority: 'High' | 'Medium' | 'Low';
    confidence: number;
    summary: string;
    suggestion: string;
    requires_reply: boolean;
    follow_up_needed: boolean;
}

export interface Email {
    id: string;
    threadId: string;
    subject: string;
    sender: string;
    recipient: string;
    date: string;
    snippet: string;
    body: string;
    fetched_at: string;
    classification: Classification | null;
}

export interface Draft {
    id: string;
    email_id: string;
    draft_text: string;
    created_at: string;
    was_sent: boolean;
}

export interface Analytics {
    total_emails: number;
    total_classified: number;
    total_drafts: number;
    category_distribution: Record<string, number>;
    priority_distribution: { High: number; Medium: number; Low: number };
    requires_reply_count: number;
    follow_up_count: number;
    avg_confidence: number;
}

export interface AuthStatus {
    authenticated: boolean;
}

// ─── RAG (search & answers over the mailbox) ─────────────────────────────────

export interface RagSource {
    n: number;
    email_id: string;
    thread_id: string;
    subject: string;
    sender: string;
    date: string;
    source_type: 'email' | 'sent' | 'attachment';
    attachment: string | null;
    page: number | null;
    snippet: string;
    highlights: string[];
}

export interface AskResponse {
    found: boolean;
    answer: string;
    sources: RagSource[];
    mode: 'llm' | 'extractive' | 'none';
    retrieved_email_ids: string[];
}

export interface RagStatus {
    mode: 'demo' | 'gmail';
    emails_indexed: number;
    sent_indexed: number;
    attachments: number;
    chunks: number;
    embedder: string;
    reranker: string | null;
    llm_available: boolean;
}

export interface AttachmentInfo {
    filename: string;
    pages: number;
    size_bytes: number;
    searchable: boolean;
}

export interface DraftResponse {
    reply_draft: string;
    /** Same draft with [n] markers, for showing where each fact came from. Never send this one. */
    reply_draft_cited?: string;
    sources?: RagSource[];
    unsourced?: string[];
}

export interface EvalRow {
    question: string;
    kind: 'answerable' | 'not_found';
    retrieved: string[];          // subjects of the top 5 emails found
    retrieved_ids?: string[];     // their ids (runs made before this field existed lack it)
    expected?: string;
    rank?: number | null;
    answer?: string;
    answer_correct?: boolean | null;
    passed?: boolean | null;
}

export interface EvalResults {
    created_at: string;
    questions: number;
    answerable: number;
    hit_rate_at_5: number | null;
    mrr: number | null;
    answer_accuracy: number | null;
    not_found_total: number;
    not_found_correct: number | null;
    embedder: string;
    reranker: string | null;
    answers_by: string;
    question_set?: string;
    rows: EvalRow[];
}
