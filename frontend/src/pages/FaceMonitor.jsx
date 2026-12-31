import { useEffect, useRef, useState } from "react";
import { mediaApi } from "../components/liveMedia";
import { apiFetch } from "../components/api";
import { useWorkspaceTheme } from "../components/useWorkspaceTheme";
import ThemeSwitch from "../components/ThemeSwitch";
import MonitorHeading from "../components/MonitorHeading";
import SoundMonitor from "../components/SoundMonitor";
import "./FaceMonitor.css";

const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

export default function FaceMonitor() {
    const [theme, setTheme] = useWorkspaceTheme();
    const [patients, setPatients] = useState([]);
    const [directoryError, setDirectoryError] = useState(false);
    const [directoryAttempt, setDirectoryAttempt] = useState(0);
    const [patient, setPatient] = useState(() => {
        const id = Number(new URLSearchParams(window.location.search).get("patient_id"));
        return Number.isInteger(id) && id > 0 ? String(id) : "";
    });
    const [patientCode, setPatientCode] = useState("TEST-01");
    const [running, setRunning] = useState(false);
    const [status, setStatus] = useState(null);
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState("Choose a patient or use a test code, then start the face monitor.");
    const [report, setReport] = useState("");
    const [reportFiles, setReportFiles] = useState(null);
    const active = useRef(false);

    useEffect(() => {
        let live = true;
        mediaApi("/care/patients").then(rows => { if (live) { setPatients(rows); setDirectoryError(false); } })
            .catch(() => { if (live) setDirectoryError(true); });
        return () => {
            live = false;
            if (active.current) apiFetch("/care/face-monitor/stop", { method: "POST", keepalive: true,
                headers: { "Content-Type": "application/json" }, body: "{}" }).catch(() => {});
        };
    }, [directoryAttempt]);

    useEffect(() => {
        if (!running) return undefined;
        let live = true;
        let timer;
        async function poll() {
            try {
                const data = await mediaApi("/care/face-monitor/status");
                if (!live) return;
                setStatus(data);
                if (data.error) setMessage(data.error);
                if (!data.running) { setRunning(false); return; }
            } catch { if (live) setMessage("Face monitor status could not be read. Check the backend."); }
            if (live) timer = setTimeout(poll, 350);
        }
        poll();
        return () => { live = false; clearTimeout(timer); };
    }, [running]);

    async function start() {
        setBusy(true);
        const selected = patients.find(item => item.id === Number(patient));
        const code = selected?.room ? `BED-${selected.room}` : patientCode.trim() || "TEST-01";
        try {
            await mediaApi("/care/face-monitor/start", {
                patient: code, patient_id: selected?.id || null, camera: 0,
            });
            active.current = true;
            setRunning(true); setStatus(null); setReport(""); setReportFiles(null); setPatientCode(code);
            setMessage("Camera is starting. Wait for the live image, then record the baseline while the patient is comfortable.");
        } catch (error) { setMessage(error.message); }
        finally { setBusy(false); }
    }

    async function recordBaseline(action = "record") {
        setBusy(true);
        try {
            await mediaApi("/care/face-monitor/baseline", { action });
            setMessage("Recording the relaxed face for three seconds. Keep the patient comfortable.");
            for (let attempt = 0; attempt < 50; attempt++) {
                await wait(300);
                const data = await mediaApi("/care/face-monitor/status");
                setStatus(data);
                if (data.baseline_error) throw new Error(data.baseline_error);
                if (data.baseline_waiting) {
                    setMessage("This baseline may not look relaxed. Record again or choose Use this baseline.");
                    return;
                }
                if (data.face) {
                    setMessage("Face monitor is running with the Command Prompt scoring, alert and report logic.");
                    return;
                }
            }
            throw new Error("Baseline capture timed out. Check the camera image and try again.");
        } catch (error) { setMessage(error.message); }
        finally { setBusy(false); }
    }

    async function acknowledge() {
        await mediaApi("/care/face-monitor/acknowledge", {}).catch(error => setMessage(error.message));
        setStatus(value => value ? { ...value, alert: null } : value);
    }

    async function stop() {
        setBusy(true);
        try {
            const result = await mediaApi("/care/face-monitor/stop", {});
            active.current = false; setRunning(false); setStatus(null);
            setReport(result.report || "No monitor report was generated.");
            setReportFiles(result.files || null);
            setMessage("Monitoring ended. The Command Prompt style session report is ready.");
        } catch (error) { setMessage(error.message); }
        finally { setBusy(false); }
    }

    function downloadReport() {
        const url = URL.createObjectURL(new Blob([report], { type: "text/plain" }));
        const anchor = document.createElement("a"); anchor.href = url; anchor.download = "face-monitor-session-summary.txt"; anchor.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    const face = status?.face;
    return <main className="face-monitor-page" data-theme={theme}>
        <header className="face-monitor-header"><MonitorHeading patientId={patient} title="Facial &amp; Audio Cue Monitoring" /><nav><ThemeSwitch theme={theme} onChange={setTheme}/></nav></header>
        <section className="face-monitor-layout">
            <div className="face-monitor-column"><div className="face-monitor-video"><div className="face-monitor-video-title"><strong>Live face tracker</strong><span className={running ? "live" : ""}>{running ? "Camera active" : "Camera off"}</span></div>{running ? <img src="/care/face-monitor/video" alt="Live face monitor with facial landmarks and score overlay"/> : <div className="face-monitor-empty">Start the face monitor to open the laptop camera.</div>}<p>The live panel displays the same face score, face description, movement list and feeling bars as the tested face monitor.</p></div>
            <SoundMonitor running={running} patientCode={patientCode} patientId={Number(patient) || null}/></div>
            <aside className="face-monitor-card"><label>Patient record<select value={patient} disabled={running} onChange={event => setPatient(event.target.value)}><option value="">Use a test code</option>{patients.map(row => <option value={row.id} key={row.id}>{row.name} · Room {row.room}</option>)}</select></label>
                {directoryError && <p role="alert">Patient directory unavailable. <button type="button" disabled={running} onClick={() => setDirectoryAttempt(n => n + 1)}>Retry</button></p>}
                {!patient && <label>Test or bed code<input value={patientCode} disabled={running} onChange={event => setPatientCode(event.target.value)} maxLength={32}/></label>}
                <div className="face-monitor-score"><small>FACE SCORE</small><strong>{face ? `${face.face_score} / 2` : "—"}</strong><span>{face ? `${face.feeling} · ${face.state}` : "Waiting for relaxed baseline"}</span>{face?.movements?.length > 0 && <p>{face.movements.join(", ")}</p>}</div>
                {status?.baseline_warning && <div className="face-monitor-baseline-warning"><strong>Baseline review</strong><p>This face may not have been relaxed.</p><button disabled={busy} onClick={() => recordBaseline("accept")}>Use this baseline</button></div>}
                {status?.alert && <div className={"face-monitor-alert " + (status.alert.level === "CHECK NOW" ? "urgent" : "soon")}><strong>{status.alert.level}</strong><span>{status.alert.reason}</span><button onClick={acknowledge}>Acknowledge alert</button></div>}
                {status?.alert_store_error && <p className="face-monitor-status" role="alert">A face observation could not be saved to the nurse alert feed. Check the backend database.</p>}
                <div className="face-monitor-controls">{!running ? <button disabled={busy} onClick={start}>Start face monitor</button> : !face && !status?.baseline_warning ? <button disabled={busy || !status?.has_frame} onClick={() => recordBaseline()}>{busy ? "Recording relaxed baseline…" : "Record relaxed baseline"}</button> : <><button disabled={busy} onClick={() => recordBaseline("retry")}>R · New relaxed baseline</button><button disabled={busy} onClick={stop}>Q · End monitor and create report</button></>}{report && <button className="secondary" onClick={downloadReport}>Download session report</button>}</div>
                <small className="face-monitor-status" role="status">{message}</small>
            </aside>
        </section>
        {report && <section className="face-monitor-report-wrap"><h2>Session report</h2><pre className="face-monitor-report">{report}</pre>{reportFiles && <p className="face-monitor-saved-files">Saved for this patient in the backend reports folder<br/>CSV: {reportFiles.csv}<br/>Event log: {reportFiles.log}<br/>Summary: {reportFiles.summary}</p>}</section>}
    </main>;
}
