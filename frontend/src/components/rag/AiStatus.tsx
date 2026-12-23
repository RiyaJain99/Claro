import { useEffect, useState } from 'react'
import { AlertTriangle } from 'lucide-react'
import { api, type AiHealth } from '../../api/client'

/**
 * Says plainly when Groq isn't working (no key, rejected key, retired model),
 * so a 401 deep in the logs doesn't look like a broken app.
 */
export default function AiStatus() {
    const [health, setHealth] = useState<AiHealth | null>(null)
    useEffect(() => { api.aiHealth().then(setHealth).catch(() => setHealth(null)) }, [])
    if (!health || health.ok) return null
    return (
        <div role="status" className="flex items-start gap-2.5 bg-warning-container text-on-warning-container rounded-md px-4 py-3">
            <AlertTriangle size={17} className="shrink-0 mt-0.5" />
            <p className="font-body text-body-md">
                <span className="font-label text-label-lg">AI is off.</span> {health.error} Until it's fixed, answers show the
                closest matching sentence from your emails, and drafts and labels are unavailable.
            </p>
        </div>
    )
}
