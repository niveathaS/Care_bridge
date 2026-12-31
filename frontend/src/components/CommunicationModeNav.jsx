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
            <img src="/images/patient-pulse.png" alt="" />
            <span><strong>Breathing &amp; Movement</strong><small>Separate movement and breathing observations</small></span>
        </a>
    </nav>;
}