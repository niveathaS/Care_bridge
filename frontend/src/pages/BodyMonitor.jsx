import { useEffect, useState } from "react";
import { mediaApi } from "../components/liveMedia";
import { useWorkspaceTheme } from "../components/useWorkspaceTheme";
import ThemeSwitch from "../components/ThemeSwitch";
import "./BodyMonitor.css";

export default function BodyMonitor() {
    const [theme, setTheme] = useWorkspaceTheme();
    const [patients, setPatients] = useState([]);
    const [patient, setPatient] = useState(new URLSearchParams(location.search).get("patient_id") || "");
    const [code, setCode] = useState("BED-12");
    const [running, setRunning] = useState(false);
    const [status, setStatus] = useState(null);
    const [report, setReport] = useState("");
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState("Choose a patient or test code, then start the separate body monitor.");

    useEffect(() => { mediaApi("/care/patients").then(setPatients).catch(() => {}); }, []);
    useEffect(() => {
        if (!running) return undefined;
        let live = true;
        const timer = setInterval(async () => {
            try {
                const data = await mediaApi("/care/body-monitor/status");
                if (!live) return;
                setStatus(data);
                if (data.status?.startsWith("Monitor stopped:")) { setMessage(data.status); setRunning(false); }
                if (data.report) setReport(data.report);
            } catch { if (live) setMessage("Body monitor backend unavailable. Check the backend terminal."); }
        }, 1000);
        return () => { live = false; clearInterval(timer); };
    }, [running]);

    async function start() {
        setBusy(true);
        const selected = patients.find(row => row.id === Number(patient));
        const patientCode = selected?.room ? `BED-${selected.room}` : code.trim() || "BED-12";
        try {
            await mediaApi("/care/body-monitor/start", { patient: patientCode, patient_id: selected?.id || null, camera: 0 });
            setRunning(true); setReport("");
            setMessage("Camera started. In the OpenCV selection window, mark the chest and tummy, press Enter, then mark the whole bed and press Enter.");
        } catch (error) { setMessage(error.message); }
        finally { setBusy(false); }
    }

    async function stop() {
        setBusy(true);
        try {
            const result = await mediaApi("/care/body-monitor/stop", {});
            setRunning(false); setStatus(null); setReport(result.report || "No report was generated.");
            setMessage("Monitoring ended. The session summary and CSV were saved by the backend.");
        } catch (error) { setMessage(error.message); }
        finally { setBusy(false); }
    }

    function download() {
        const url = URL.createObjectURL(new Blob([report], { type: "text/plain" }));
        const a = document.createElement("a"); a.href = url; a.download = "body-monitor-session-report.txt"; a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    return <main className="face-monitor-page body-monitor-page" data-theme={theme}>
        <header className="face-monitor-header"><div><small>CareBridge · Patient communication</small><h1>Breathing &amp; movement monitor</h1><p>Separate observation section · one camera session at a time</p></div><nav><a href="?patient=1&mode=face">Face monitor</a><ThemeSwitch theme={theme} onChange={setTheme}/><a href="/">Return to portal</a></nav></header>
        <section className="face-monitor-warning"><strong>Prototype observation tool</strong><span>Camera estimates are not a breathing or sleep diagnosis, and cannot detect airflow reliably. Keep the hospital call system and bedside checks available.</span></section>
        <section className="face-monitor-layout">
            <div className="face-monitor-video"><div className="face-monitor-video-title"><strong>Body camera</strong><span className={running ? "live" : ""}>{running ? "Camera session active" : "Camera off"}</span></div>
                {running ? <img src="/care/body-monitor/video" alt="Body monitor camera view"/> : <div className="face-monitor-empty">Start monitoring to open the laptop camera.</div>}
                <p>{running && !status?.configured ? "Complete the two selection windows on this laptop. The image view will appear after setup." : "The chest/tummy region estimates visible motion. A dark or unusable image is reported as unavailable, not as breathing."}</p>
            </div>
            <aside className="face-monitor-card">
                <label>Patient record<select value={patient} disabled={running} onChange={e => setPatient(e.target.value)}><option value="">Use a test code</option>{patients.map(row => <option key={row.id} value={row.id}>{row.name} · Room {row.room}</option>)}</select></label>
                {!patient && <label>Test or bed code<input value={code} disabled={running} onChange={e => setCode(e.target.value)} maxLength={32}/></label>}
                <div className="face-monitor-score"><small>BREATHING OBSERVATION</small><strong>{status?.breaths_per_minute == null ? (status?.status || "—") : `${status.breaths_per_minute} / min`}</strong><span>Movement: {status?.movement || "Waiting"}{status?.movement_percent != null ? ` · ${status.movement_percent}%` : ""}</span></div>
                <div className="face-monitor-score"><small>EYE CLOSURE OBSERVATION</small><strong>{status?.eyes_closed_seconds >= 30 ? "Sustained" : status?.eyes_closed ? "Eyes closed" : "Not sustained"}</strong><span>{status?.eye_observation || "Eyes are not a reliable sleep test."}</span></div>
                {status?.alert && !status.alert.acknowledged && <div className="face-monitor-alert urgent"><strong>{status.alert.level}</strong><span>{status.alert.reason}</span></div>}
                <div className="face-monitor-controls">{!running ? <button disabled={busy} onClick={start}>Start body monitor</button> : <button disabled={busy} onClick={stop}>End monitoring and create report</button>}{report && <button className="secondary" onClick={download}>Download session report</button>}</div>
                <small className="face-monitor-status" role="status">{message}</small>
            </aside>
        </section>
        {report && <section className="face-monitor-report-wrap"><h2>Session report</h2><pre className="face-monitor-report">{report}</pre></section>}
    </main>;
}
