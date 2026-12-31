export default function MonitorHeading({ patientId, title }) {
    const suffix = patientId ? "&patient_id=" + encodeURIComponent(patientId) : "";
    return <div className="monitor-heading-line">
        <a className="monitor-back" href={"?patient=1" + suffix} aria-label="Previous: patient communication">
            <span aria-hidden="true">←</span>
        </a>
        <img className="monitor-brand-mark" src="/images/carebridge-brand-mark.png" alt="" />
        <h1>{title}</h1>
    </div>;
}