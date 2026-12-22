import { useRef, useState } from "react";
import "./CommunicationBoard.css";
import { communicationNeeds as cards } from "./communicationNeeds";
import NeedIllustration from "./NeedIllustration";

export default function CommunicationBoard({ patientId, onRequestSent }) {
    const [pending, setPending] = useState(null);
    const [sending, setSending] = useState(false);
    const [message, setMessage] = useState("");
    const [failed, setFailed] = useState(false);
    const submission = useRef(null);

    function select(card) {
        setPending(card);
        submission.current = crypto.randomUUID();
        setMessage("");
        setFailed(false);
    }

    async function confirmRequest() {
        if (!pending || sending) return;
        setSending(true);
        setFailed(false);
        setMessage("");
        try {
            const response = await fetch("/care/requests", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    submission: submission.current, patient_id: patientId,
                    need: pending.id, source: "manual", confirmed: true,
                }),
            });
            if (!response.ok) throw new Error();
            setMessage(pending.label + " sent to patient requests.");
            setPending(null);
            onRequestSent?.();
        } catch {
            setFailed(true);
            setMessage("Delivery could not be confirmed. Check patient requests or retry.");
        } finally {
            setSending(false);
        }
    }

    return <section className="communication-section">
        <div className="communication-heading">
            <div><h2>Patient communication</h2><p>Select a need, then confirm to send it to patient requests.</p></div>
            <span className="communication-status">Communication board</span>
        </div>
        <div className="communication-grid">
            {cards.map(card => <button type="button" key={card.id} disabled={sending}
                className={`communication-card need-${card.category} ${pending?.id === card.id ? "selected" : ""}`}
                onClick={() => select(card)} aria-pressed={pending?.id === card.id}>
                <NeedIllustration name={card.id} /><span>{card.label}</span>
            </button>)}
        </div>
        {pending && <div className="communication-confirm">
            <p>Confirm this request: <strong>{pending.label}</strong>?</p>
            <div className="communication-actions">
                <button type="button" disabled={sending} onClick={confirmRequest}>
                    {sending ? "Sending…" : failed ? "Retry request" : "Confirm request"}
                </button>
                <button type="button" disabled={sending} onClick={() => { setPending(null); setMessage(""); setFailed(false); }}>Cancel</button>
            </div>
        </div>}
        {message && <p className="communication-feedback" role={failed ? "alert" : "status"}>
            {message} {!failed && <a href="#patient-requests">View requests ↑</a>}
        </p>}
    </section>;
}
