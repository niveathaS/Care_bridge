import { useState } from "react";

export default function PatientDirectory({ snapshot, onSelect }) {
    const [query, setQuery] = useState("");
    const term = query.trim().toLowerCase();
    const visible = snapshot.patients.filter(p => (p.name + " " + p.room).toLowerCase().includes(term));
    return <section className="patient-directory ops-directory" aria-label="Patient directory">
        <div className="ops-section-heading"><div><span className="workspace-eyebrow">Care coordination</span>
            <h2>Patient directory</h2></div><span className="ops-pill">{snapshot.errors.patients ? "Unavailable" : visible.length + " shown"}</span></div>
        <label className="directory-search">Search name or room<input type="search" value={query} onChange={e => setQuery(e.target.value)} placeholder="Name or room" /></label>
        {snapshot.errors.patients && <p role="alert">Patient directory updates unavailable.</p>}
        {!snapshot.loaded && <p>Loading patients...</p>}
        {snapshot.loaded && !visible.length && !snapshot.errors.patients && <p>No matching patients.</p>}
        <div className="ops-directory-list">{visible.map(p =>
            <button className="directory-item" key={p.id} onClick={() => onSelect(p)}>
                <span className="directory-avatar" aria-hidden="true">{p.name.charAt(0)}</span>
                <span><strong>{p.name}</strong><small>Room {p.room || "Not assigned"}</small></span>
            </button>)}</div>
    </section>;
}
