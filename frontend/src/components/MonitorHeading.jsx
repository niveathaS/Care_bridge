export default function MonitorHeading({ patientId, title, description }) {
    const suffix = patientId ? "&patient_id=" + encodeURIComponent(patientId) : "";
    return <div>
        <div className="monitor-heading-line">
            <a className="monitor-back" href={"?patient=1" + suffix} aria-label="Previous: patient communication">
                <span aria-hidden="true">←</span> Previous
            </a>
            <small>CareBridge · Patient communication</small>
        </div>
        <h1>{title}</h1><p>{description}</p>
    </div>;
}