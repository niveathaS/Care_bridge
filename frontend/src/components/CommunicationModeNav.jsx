export default function CommunicationModeNav({ patientId }) {
    const suffix = patientId ? "&patient_id=" + encodeURIComponent(patientId) : "";
    return <nav className="communication-mode-nav" aria-label="Patient communication tools">
        <a className="communication-mode-active" aria-current="page" href={"?patient=1" + suffix}>
            <img src="/images/patient-eye.jpg" alt="" />
            <span><strong>Eye communication</strong><small>Gaze selection and request confirmation</small></span>
        </a>
        <a href={"?patient=1&mode=face" + suffix}>
            <img src="/images/patient-face.png" alt="" />
            <span><strong>Facial movement monitor</strong><small>Live facial score, alerts and session report</small></span>
        </a>
        <a href={"?patient=1&mode=body" + suffix}>
            <span className="communication-mode-symbol" aria-hidden="true">
                <svg viewBox="0 0 48 48" fill="none"><path d="M4 25h8l4-11 7 22 6-17 4 6h11" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/></svg>
            </span>
            <span><strong>Breathing &amp; Movement</strong><small>Separate movement and breathing observations</small></span>
        </a>
    </nav>;
}