import { useEffect, useState } from "react";

export default function PatientDirectory({ selected, onSelect }) {
    const [patients, setPatients] = useState([]);
    const [query, setQuery] = useState("");
    const [error, setError] = useState("");
    const [loaded, setLoaded] = useState(false);
    const [attempt, setAttempt] = useState(0);

    useEffect(() => {
        const controller = new AbortController();
        async function load() {
            try {
                const response = await fetch("/care/patients", { signal: controller.signal });
                if (!response.ok) throw new Error();
                const data = await response.json();
                if (!controller.signal.aborted) {
                    setPatients(data);
                    setLoaded(true);
                    setError("");
                }
            } catch {
                if (!controller.signal.aborted) setError("Patient directory unavailable.");
            }
        }
        load();
        return () => controller.abort();
    }, [attempt]);

    const term = query.trim().toLowerCase();
    const visible = patients.filter(p => (p.name + " " + p.room).toLowerCase().includes(term));

    return <aside className="patient-directory" aria-label="Patient directory">
        <div className="directory-heading"><span className="workspace-eyebrow">Directory</span>
            <h2>Patients</h2><p>Filter the request list by patient.</p></div>
        <label className="directory-search">Search name or room
            <input type="search" value={query} onChange={e => setQuery(e.target.value)} placeholder="Name or room" />
        </label>
        <button type="button" className={"directory-item" + (!selected ? " is-selected" : "")}
            aria-pressed={!selected} onClick={() => onSelect(null)}>
            <span className="directory-avatar" aria-hidden="true">∑</span>
            <span><strong>All patients</strong><small>Entire directory</small></span>
        </button>
        {error && <div className="directory-error" role="alert">{error}
            <button type="button" className="workspace-button" onClick={() => setAttempt(n => n + 1)}>Retry</button>
        </div>}
        {!loaded && !error && <p className="directory-hint">Loading patients…</p>}
        {loaded && !visible.length && <p className="directory-hint">No matching patients.</p>}
        <div className="directory-list">
            {visible.map(p => <button type="button" key={p.id}
                className={"directory-item" + (selected?.id === p.id ? " is-selected" : "")}
                aria-pressed={selected?.id === p.id} onClick={() => onSelect(p)}>
                <span className="directory-avatar" aria-hidden="true">{p.name.charAt(0)}</span>
                <span><strong>{p.name}</strong>
                    <small>Room {p.room || "Not assigned"}{p.age == null ? "" : " · Age " + p.age}</small>
                    {p.gender && <small>{p.gender}</small>}
                    {p.care_notes && <small>{p.care_notes}</small>}
                </span>
            </button>)}
        </div>
    </aside>;
}
