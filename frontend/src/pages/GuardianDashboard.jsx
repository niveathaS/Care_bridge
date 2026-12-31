import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "../components/api";
import "./GuardianDashboard.css";

const label = value => value ? value.replaceAll("_", " ") : "Not recorded";

export default function GuardianDashboard({ onLogout }) {
    const [patients, setPatients] = useState([]);
    const [selectedId, setSelectedId] = useState(null);
    const [state, setState] = useState("loading");
    const [updated, setUpdated] = useState(null);
    const load = useCallback(async () => {
        try {
            const response = await apiFetch("/care/guardian/workspace", { signal: AbortSignal.timeout(10000) });
            if (!response.ok) throw new Error();
            const data = await response.json();
            if (!Array.isArray(data.patients)) throw new Error();
            setPatients(data.patients);
            setSelectedId(id => data.patients.some(p => p.id === id) ? id : data.patients[0]?.id ?? null);
            setUpdated(new Date());
            setState("ready");
        } catch { setState("error"); }
    }, []);
    useEffect(() => {
        const first = setTimeout(load, 0);
        const interval = setInterval(load, 30000);
        return () => { clearTimeout(first); clearInterval(interval); };
    }, [load]);
    const patient = patients.find(p => p.id === selectedId);
    return <div className="guardian-dashboard">
        <header className="guardian-header"><div className="guardian-brand">
            <img src="/images/carebridge-brand-mark.png" width="42" height="42" alt="" />
            <div><strong>CareBridge</strong><div>Guardian workspace</div></div></div>
            <button onClick={onLogout}>Sign out</button></header>
        <main className="guardian-main"><div className="guardian-welcome"><h1>Guardian workspace</h1>
            <p>Care updates for your linked patients.</p></div>
            <button onClick={load}>Refresh updates</button>
            {state === "loading" && <p role="status">Loading patient records…</p>}
            {state === "error" && <p role="alert">Updates are unavailable. Any displayed information may be out of date.</p>}
            {updated && <p>Last updated {updated.toLocaleString()}</p>}
            {state === "ready" && !patients.length && <p>No patient records are linked to this account.</p>}
            {patient && <>
                {patients.length > 1 && <label>Patient <select value={selectedId} onChange={e => setSelectedId(Number(e.target.value))}>
                    {patients.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select></label>}
                <section className="guardian-section patient-profile"><h2>Patient profile</h2><h3>{patient.name}</h3>
                    <div className="patient-details"><p>Age: {patient.age ?? "Not recorded"}</p>
                    <p>Room: {patient.room || "Not assigned"}</p><p>Gender: {patient.gender || "Not recorded"}</p></div></section>
                <div className="guardian-grid"><section className="guardian-section"><h2>Treatment progress</h2><p>{label(patient.progress?.status)}</p></section>
                    <section className="guardian-section"><h2>Medication review</h2><p>{label(patient.medication_review?.status)}</p>
                    <p>Medication schedules are not available in this workspace.</p></section></div>
                <section className="guardian-section recent-updates"><h2>Recent patient requests</h2>
                    {!patient.requests.length ? <p>No requests recorded.</p> : <ul>{patient.requests.map((r, i) =>
                        <li key={i}>{label(r.need)} · {label(r.status)} · {new Date(r.created).toLocaleString()}</li>)}</ul>}
                </section>
            </>}
        </main>
    </div>;
}
