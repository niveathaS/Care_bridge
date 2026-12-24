import { useCallback, useEffect, useRef, useState } from "react";
import "./PatientAssist.css";
import "./PortalIllustrations.css";
import { communicationNeeds as needs } from "../components/communicationNeeds";
import NeedIllustration from "../components/NeedIllustration";
import ThemeSwitch from "../components/ThemeSwitch";
import { useWorkspaceTheme } from "../components/useWorkspaceTheme";
import { mediaApi, usePatientMicrophone } from "../components/liveMedia";
import { advanceDwell, confirmationArm, emptyDwell, gazeZone } from "../components/gazeDwell";

// Keep these positions in sync with gaze_tracking_v3.py and the CMD tracker.
const centres = Array.from({ length: 6 }, (_, i) => [((i % 3) + .5) / 3, (Math.floor(i / 3) + .5) / 2]);
const targets = [[.5,.5],[.06,.08],[.5,.08],[.94,.08],[.94,.5],[.94,.92],
    [.5,.92],[.06,.92],[.06,.5],[.28,.29],[.72,.29],[.72,.71],[.28,.71], ...centres];
const checkOrder = [0, 3, 1, 4, 2, 5];
const checks = checkOrder.map(i => {
    const [x, y] = centres[i];
    return [x + (i % 3 === 2 ? -.035 : .035), y + (i < 3 ? .045 : -.045)];
});
const checkNames = ["Water", "Position", "Emergency", "Toilet", "Discomfort", "Hunger"];
function boardLayout(element) {
    if (!element) return null;
    const { x, y, width, height } = element.getBoundingClientRect();
    return [x, y, width, height];
}
function sameLayout(a, b) {
    return Boolean(a && b && a.every((value, i) => Math.abs(value - b[i]) <= 4));
}
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

export default function PatientAssist() {
    const [theme, setTheme] = useWorkspaceTheme();
    const [patients, setPatients] = useState([]);
    const [patientLoadState, setPatientLoadState] = useState("loading");
    const [patientLoadError, setPatientLoadError] = useState("");
    const [patientLoadAttempt, setPatientLoadAttempt] = useState(0);
    const [patient, setPatient] = useState(() => {
        const id = Number(new URLSearchParams(window.location.search).get("patient_id"));
        return Number.isInteger(id) && id > 0 ? id : 1;
    });
    const [session, setSession] = useState(null);
    const [mode, setMode] = useState("off");
    const [step, setStep] = useState("choose");
    const [selection, setSelection] = useState(0);
    const [target, setTarget] = useState(0);
    const [phase, setPhase] = useState("train");
    const [collecting, setCollecting] = useState(false);
    const [report, setReport] = useState(null);
    const [point, setPoint] = useState(null);
    const [quality, setQuality] = useState("");
    const [faceStatus, setFaceStatus] = useState({ label: "NO FACE", score: 0, movements: [] });
    const [zone, setZone] = useState("");
    const [progress, setProgress] = useState(0);
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState("Choose a patient, then start the camera with their permission.");
    const sessionRef = useRef(null);
    const boardRef = useRef(null);
    const layoutRef = useRef(null);
    const current = useRef({ step: "choose", selection: 0, submission: null });
    const confirmArm = useRef({ armed: false, since: null, last: null });
    const mic = usePatientMicrophone(session);

    useEffect(() => {
        let active = true;
        setPatientLoadState("loading");
        mediaApi("/care/patients").then(data => {
            if (!active) return;
            setPatients(data);
            setPatient(current => data.some(item => item.id === current) ? current : (data[0]?.id || 1));
            setPatientLoadState(data.length ? "ready" : "empty");
            setPatientLoadError("");
        })
            .catch(error => {
                if (active) {
                    setPatientLoadState("error");
                    setPatientLoadError(error.message);
                    setMessage("Patient records could not be loaded. Check that the backend is running, then retry.");
                }
            });
        function releaseCamera() {
            if (sessionRef.current) {
                fetch("/patient-assist/camera/stop", { method: "POST", keepalive: true,
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ session_id: sessionRef.current }) }).catch(() => {});
            }
        }
        window.addEventListener("pagehide", releaseCamera);
        return () => {
            active = false;
            window.removeEventListener("pagehide", releaseCamera);
            releaseCamera();
        };
    }, [patientLoadAttempt]);

    useEffect(() => {
        window.addEventListener("pagehide", mic.stop);
        return () => window.removeEventListener("pagehide", mic.stop);
    }, [mic.stop]);

    const clearDwell = useCallback(() => { setZone(""); setProgress(0); }, []);
    const changeStep = useCallback(next => {
        current.current.step = next;
        setStep(next);
        clearDwell();
    }, [clearDwell]);

    const choose = useCallback(index => {
        confirmArm.current = { armed: false, since: null, last: null };
        current.current.selection = index;
        current.current.submission = crypto.randomUUID();
        setSelection(index);
        changeStep("confirm");
        setMessage("Request selected. Look between the buttons briefly, then hold Confirm for 1.9 seconds.");
    }, [changeStep]);

    const send = useCallback(async source => {
        if (current.current.step !== "confirm") return;
        changeStep("waiting");
        try {
            await mediaApi("/care/requests", {
                submission: current.current.submission, patient_id: patient,
                need: needs[current.current.selection].id, source, confirmed: true,
            });
            changeStep("sent");
            setMessage("Request sent to the nurse.");
        } catch {
            changeStep("confirm");
            setMessage("Delivery could not be confirmed. Check the nurse feed before retrying.");
        }
    }, [changeStep, patient]);

    async function start() {
        setBusy(true);
        const id = crypto.randomUUID();
        sessionRef.current = id;
        try {
            await mediaApi("/patient-assist/camera/start", { patient_id: patient, session_id: id });
            setSession(id);
            changeStep("choose");
            layoutRef.current = null;
            setReport(null);
            setPoint(null);
            setPhase("train");
            setTarget(0);
            setMode("ready");
            setMessage("Camera is ready. Make sure the patient's face is visible, then begin calibration.");
            requestAnimationFrame(() => boardRef.current?.scrollIntoView({ block: "center", behavior: "instant" }));
        } catch (error) {
            sessionRef.current = null;
            setMessage(error.message);
        } finally { setBusy(false); }
    }

    async function stop() {
        const id = sessionRef.current;
        sessionRef.current = null;
        setSession(null);
        layoutRef.current = null;
        setPoint(null);
        mic.stop();
        setMode("off");
        changeStep("choose");
        if (!id) return;
        try {
            const result = await mediaApi("/patient-assist/camera/stop", { session_id: id });
            setMessage(result.stopped ? "Camera and microphone stopped." : "Camera is still stopping.");
        } catch { setMessage("Camera stop could not be confirmed. Stop the backend if the camera remains active."); }
    }

    useEffect(() => {
        if (!session || mode !== "calibrate") return;
        let active = true;
        async function captureTarget(capturePhase, index) {
            setCollecting(false);
            setPhase(capturePhase);
            setTarget(index);
            setMessage(capturePhase === "train"
                ? "Look at calibration dot " + (index + 1) + " of " + targets.length + ". Keep your eyes comfortable."
                : "Look at the check dot for " + checkNames[index] + ".");
            await wait(1000);
            if (!active) return;
            setCollecting(true);
            await mediaApi("/patient-assist/camera/calibration/capture", { session_id: session, phase: capturePhase, index });
            for (let n = 0; n < 60; n++) {
                await wait(250);
                if (!active) return;
                const status = await mediaApi("/patient-assist/camera/status?session_id=" + session);
                if (!status.running) throw new Error(status.error || "Camera stopped.");
                const capture = status.guided_capture;
                if (capture?.done && capture.phase === capturePhase && capture.index === index) {
                    if (capture.error) throw new Error(capture.error);
                    return;
                }
            }
            throw new Error("Target capture timed out. Stop and restart the camera.");
        }
        async function calibrate() {
            try {
                await wait(500);
                if (!active) return;
                layoutRef.current = boardLayout(boardRef.current);
                await mediaApi("/patient-assist/camera/calibration/reset", { session_id: session });
                for (let i = 0; i < targets.length && active; i++) await captureTarget("train", i);
                if (!active) return;
                await mediaApi("/patient-assist/camera/calibration/fit", { session_id: session });
                for (let i = 0; i < checks.length && active; i++) await captureTarget("validate", i);
                if (!active) return;
                const dimensions = boardLayout(boardRef.current);
                const result = await mediaApi("/patient-assist/camera/calibration/validate", {
                    session_id: session,
                    width: Math.max(1, Math.round(dimensions?.[2] || window.innerWidth)),
                    height: Math.max(1, Math.round(dimensions?.[3] || window.innerHeight)),
                });
                if (!active) return;
                setReport(result);
                setMode(result.passed ? "tracking" : "preview");
                setMessage(result.passed ? "Calibration passed. Gaze selection is on. Hold a request for 2.5 seconds, then Confirm for 1.9 seconds."
                    : "Some checks failed. Gaze selection is paused. Retry calibration or use manual controls.");
            } catch (error) {
                if (active) { setMode("calibration-error"); setMessage(error.message); }
            }
        }
        calibrate();
        return () => { active = false; };
    }, [session, mode]);

    useEffect(() => {
        if (!session || mode !== "ready") return undefined;
        let active = true, timer;
        async function pollReadyCamera() {
            try {
                const result = await mediaApi("/patient-assist/camera/status?session_id=" + session);
                if (!active) return;
                if (!result.running) {
                    setMode("camera-error");
                    setMessage(result.error || "Camera stopped. Start it again.");
                    return;
                }
                setQuality(result.quality || "Waiting for face");
                setFaceStatus(result.face_status || { label: "NO FACE", score: 0, movements: [] });
            } catch {
                if (active) setMessage("Camera status is unavailable. Check the backend and retry.");
            } finally {
                if (active) timer = setTimeout(pollReadyCamera, 800);
            }
        }
        pollReadyCamera();
        return () => { active = false; clearTimeout(timer); };
    }, [session, mode]);

    useEffect(() => {
        if (!session || !["calibrate", "preview", "tracking"].includes(mode)) return;
        function checkLayout() {
            if (layoutRef.current && !sameLayout(layoutRef.current, boardLayout(boardRef.current))) {
                setMode("layout-changed");
                setPoint(null);
                clearDwell();
                setMessage("The board moved. Recalibrate in its current position before using gaze.");
            }
        }
        window.addEventListener("resize", checkLayout);
        window.addEventListener("scroll", checkLayout, true);
        return () => {
            window.removeEventListener("resize", checkLayout);
            window.removeEventListener("scroll", checkLayout, true);
        };
    }, [session, mode, clearDwell]);

    useEffect(() => {
        if (!session || !["preview", "tracking"].includes(mode)) return;
        let active = true, timer, dwell = emptyDwell();
        async function poll() {
            try {
                const result = await mediaApi("/patient-assist/camera/status?session_id=" + session);
                if (!active) return;
                if (!result.running) {
                    setMode("camera-error");
                    setMessage(result.error || "Camera stopped. Stop the session and start again.");
                    clearDwell();
                    return;
                }
                if (!sameLayout(layoutRef.current, boardLayout(boardRef.current))) {
                    setMode("layout-changed"); setPoint(null); clearDwell();
                    setMessage("The board moved. Recalibrate before using gaze.");
                    return;
                }
                setPoint(result.point || null);
                setQuality(result.quality || "Waiting for eyes");
                setFaceStatus(result.face_status || { label: "NO FACE", score: 0, movements: [] });
                if (mode === "preview") return;
                if (!result.can_select) {
                    setMode("preview"); clearDwell();
                    setMessage("Validation is no longer active. Gaze selection is paused.");
                    return;
                }
                let next = document.visibilityState === "visible" ? gazeZone(result.point, current.current.step, dwell.zone) : "";
                if (current.current.step === "confirm") {
                    confirmArm.current = confirmationArm(confirmArm.current,
                        document.visibilityState === "visible" ? result.point : null, result.frame_time_ms);
                    if (!confirmArm.current.armed) next = "";
                }
                dwell = advanceDwell(dwell, next, result.frame_time_ms);
                setZone(dwell.active ? dwell.zone : "");
                setProgress(dwell.fraction);
                if (dwell.active && dwell.fraction >= 1) {
                    if (dwell.zone.startsWith("need") && current.current.step === "choose") choose(Number(dwell.zone.slice(4)));
                    else if (dwell.zone === "confirm" && current.current.step === "confirm") await send("gaze");
                    else if (dwell.zone === "cancel" && current.current.step === "confirm") {
                        changeStep("choose"); setMessage("Cancelled. Choose a request.");
                    }
                    dwell = emptyDwell();
                }
            } catch {
                dwell = emptyDwell();
                if (active) { setPoint(null); clearDwell(); setMessage("Camera signal interrupted. Selection is paused."); }
            } finally {
                if (active) timer = setTimeout(poll, 120);
            }
        }
        function visibilityChanged() {
            dwell = emptyDwell(); clearDwell();
            confirmArm.current = { armed: false, since: null, last: null };
        }
        document.addEventListener("visibilitychange", visibilityChanged);
        poll();
        return () => {
            active = false; clearTimeout(timer);
            document.removeEventListener("visibilitychange", visibilityChanged);
        };
    }, [session, mode, choose, send, changeStep, clearDwell]);

    function manualChoose(index) {
        if (mode === "calibrate" || step !== "choose") return;
        choose(index);
        setMessage("Request selected. Press Confirm to send or Cancel to choose again.");
    }

    function retryCalibration() {
        layoutRef.current = null;
        setReport(null);
        setPoint(null);
        setPhase("train");
        setTarget(0);
        setMode("calibrate");
        boardRef.current?.scrollIntoView({ block: "center", behavior: "instant" });
    }

    useEffect(() => {
        if (!session) return undefined;
        function keyboardControls(event) {
            const key = event.key.toLowerCase();
            if (event.key === "Escape") {
                event.preventDefault();
                stop();
            } else if (key === "c" && mode !== "calibrate") {
                retryCalibration();
            } else if (event.code === "Space" && mode === "ready") {
                event.preventDefault();
                setPhase("train"); setTarget(0); layoutRef.current = null;
                setMode("calibrate"); setMessage("Look at each calibration dot when it appears.");
            }
        }
        window.addEventListener("keydown", keyboardControls);
        return () => window.removeEventListener("keydown", keyboardControls);
    }, [session, mode, report, stop]);

    const calibrating = mode === "calibrate";
    const patientRecord = patients.find(item => item.id === patient);
    const marker = point && ["preview", "tracking"].includes(mode);
    const fullScreenTracker = ["calibrate", "preview", "tracking"].includes(mode);
    return <main className="assist-page" data-theme={theme}>
        <header className="assist-header">
            <div><span className="assist-eyebrow">CareBridge - Patient workspace</span><h1>Patient communication</h1></div>
            <div className="assist-header-actions"><ThemeSwitch theme={theme} onChange={setTheme} /><a href="/">Return to portal</a></div>
        </header>
        <nav className="communication-mode-nav" aria-label="Patient communication tools">
            <a className="communication-mode-active" href="?patient=1"><strong>Eye communication</strong><span>Gaze selection and request confirmation</span></a>
            <a href="?patient=1&mode=face"><strong>Facial movement monitor</strong><span>Live facial score, alerts and session report</span></a>
        </nav>
        <p className="assist-intro">Select a request, then confirm it. Keep the hospital nurse-call system available.</p>
        <label>Patient <select value={patient} disabled={Boolean(session) || step !== "choose"}
            onChange={event => setPatient(Number(event.target.value))}>
            {!patients.length && <option value={patient} disabled>
                {patientLoadState === "loading" ? "Loading patient records…" :
                    patientLoadState === "error" ? "Patient records unavailable" : "No patient records found"}
            </option>}
            {patients.map(p => <option key={p.id} value={p.id}>{p.name} - Room {p.room}</option>)}
        </select></label>
        {patientLoadError && <p className="patient-load-error" role="alert">
            Patient records did not load. {patientLoadError}
            <button type="button" onClick={() => setPatientLoadAttempt(value => value + 1)}>Retry</button>
        </p>}
        {patientLoadState === "empty" && <p className="patient-load-error" role="status">
            The patient database returned no records.
            <button type="button" onClick={() => setPatientLoadAttempt(value => value + 1)}>Reload</button>
        </p>}
        {patientRecord && <section className="patient-summary" aria-label="Selected patient details">
            <strong>{patientRecord.name}</strong>
            <span>Room {patientRecord.room || "Not assigned"}</span>
            <span>{patientRecord.age == null ? "Age not recorded" : "Age " + patientRecord.age}</span>
            <span>{patientRecord.gender || "Gender not recorded"}</span>
            {patientRecord.care_notes && <p>{patientRecord.care_notes}</p>}
        </section>}
        {session && <section className="patient-camera-preview" aria-label="Live face tracking preview">
            <div><strong>Live camera preview</strong><span>{quality || "Waiting for a face"}</span></div>
            <img src={"/care/live/sessions/" + session + "/video"} alt="Live camera with face tracking points" />
            <small>Green points show face landmarks. Facial movements are observations and do not establish how a patient feels.</small>
        </section>}
        {session && mode === "ready" && <section className="calibration-ready">
            <strong>Camera ready</strong>
            <p>Keep the head comfortable and steady. Press Start calibration to begin the same 19-point sequence used by the CMD tracker.</p>
            <button type="button" onClick={() => {
                setPhase("train"); setTarget(0); layoutRef.current = null;
                setMode("calibrate"); setMessage("Look at each calibration dot when it appears.");
            }}>Start calibration</button>
        </section>}
        {["preview", "tracking", "layout-changed"].includes(mode) && <aside className="gaze-session-tools">
            <strong>{mode === "tracking" ? "Gaze selection on" : mode === "layout-changed" ? "Recalibration needed" : "Cursor preview"}</strong>
            <span>Patient: {patientRecord?.name || "Not selected"}</span>
            <span>{quality || "Waiting for eyes"}</span>
            <span>Visible face movement: {faceStatus.label}</span>
            {!!faceStatus.movements.length && <span>{faceStatus.movements.join(", ")}</span>}
            {report && <span>{report.targets.filter(item => item.passed).length}/{report.targets.length} checks passed · Right tile {Math.round((report.right_tile_accuracy || 0) * 100)}% · Right row {Math.round((report.row_accuracy || 0) * 100)}% · Selectable {Math.round((report.selectable_accuracy || 0) * 100)}%</span>}
            {report?.typical_error_pixels != null && <span>Typical error {report.typical_error_pixels} px on {report.screen.width}×{report.screen.height}</span>}
            {mode === "preview" && <span>Selection paused because validation did not pass · C recalibrates · Esc stops camera</span>}
            {mode !== "tracking" && <button onClick={retryCalibration}>Recalibrate</button>}
            {session && !mic.enabled && <button onClick={mic.start}>Enable microphone</button>}
            {session && mic.enabled && <button onClick={mic.stop}>Stop microphone</button>}
            <span>Microphone: {mic.status}</span>
            <button onClick={stop}>Stop camera</button>
            {report && !report.passed && <span>Failed checks {report.targets.filter(item => !item.passed).map(item => item.target).join(", ")}</span>}
        </aside>}
        <div ref={boardRef} className={"assist-board" + (fullScreenTracker ? " gaze-screen" : "")} aria-label="Six patient requests">
            {step === "choose" && needs.map((need, index) => <button type="button" key={need.id}
                className={"need-zone need-" + need.category + (zone === "need" + index ? " gaze-active" : "")}
                style={{ left: ((index % 3 + .04) / 3 * 100) + "%", top: ((Math.floor(index / 3) + .05) / 2 * 100) + "%",
                    "--gaze-progress": (zone === "need" + index ? progress * 100 : 0) + "%" }}
                disabled={calibrating} onClick={() => manualChoose(index)}>
                <NeedIllustration name={need.id} /><span>{need.label}</span>
            </button>)}
            {step === "confirm" && <div className="board-confirmation">
                <h2>Confirm request</h2><p>{needs[selection].label}</p>
                <button type="button" className={"board-confirm" + (zone === "confirm" ? " dwell-active" : "")}
                    style={{ "--gaze-progress": (zone === "confirm" ? progress * 100 : 0) + "%" }}
                    onClick={() => send("manual")}>
                    <svg className="confirmation-symbol" viewBox="0 0 48 48" aria-hidden="true">
                        <circle cx="24" cy="24" r="21" />
                        <path d="m14 24 7 7 14-15" />
                    </svg>
                    <span>Confirm</span><small>Hold gaze 1.9 seconds</small>
                </button>
                <button type="button" className={"board-cancel" + (zone === "cancel" ? " dwell-active" : "")}
                    style={{ "--gaze-progress": (zone === "cancel" ? progress * 100 : 0) + "%" }}
                    onClick={() => { changeStep("choose"); setMessage("Cancelled. Choose a request."); }}>
                    <svg className="confirmation-symbol cancel-symbol" viewBox="0 0 48 48" aria-hidden="true">
                        <circle cx="24" cy="24" r="21" />
                        <path d="m17 17 14 14m0-14L17 31" />
                    </svg>
                    <span>Cancel</span>
                </button>
            </div>}
            {["sent", "waiting"].includes(step) && <div className="board-status">
                {step === "sent" ? "Request sent to nurse" : "Sending request..."}
            </div>}
            {calibrating && <div className="calibration-overlay">
                <span className="calibration-caption">{phase === "train"
                    ? "Look at the dot - calibration " + (target + 1) + "/" + targets.length
                    : "Look at the dot - check " + (target + 1) + "/" + checks.length + ": " + checkNames[target]}
                    {collecting ? " · Recording" : " · Look at dot"}</span>
                <span key={phase + ":" + target} className={"assist-dot" + (collecting ? " collecting" : " settling")} style={{ left: (phase === "train" ? targets : checks)[target][0] * 100 + "%",
                    top: (phase === "train" ? targets : checks)[target][1] * 100 + "%" }} />
            </div>}
            {session && ["preview", "tracking"].includes(mode) && <aside className="tracker-face-status">
                <img src={"/care/live/sessions/" + session + "/video"} alt="Live camera with face landmarks" />
            </aside>}
            {marker && <span className="gaze-preview-marker" aria-hidden="true"
                style={{ left: point[0] * 100 + "%", top: point[1] * 100 + "%" }} />}
        </div>
        <progress value={progress} max="1" aria-label="Gaze hold progress" />
        <p role="status">{message}</p>
        {step === "sent" && <button onClick={() => { changeStep("choose"); setMessage("Choose a request."); }}>New request</button>}
        <section className="assist-media-controls">
            <h2>Camera and microphone</h2>
            <p>Starting the camera shares the live view with the selected patient's nurse workspace. Enable the microphone only with permission.</p>
            <div>
                {!session ? <button disabled={busy || !patients.length} onClick={start}>Start camera</button>
                    : <button onClick={stop}>Stop camera and microphone</button>}
                {session && !mic.enabled && <button onClick={mic.start}>Enable microphone</button>}
                {session && mic.enabled && <button onClick={mic.stop}>Stop microphone</button>}
                {session && ["calibration-error", "layout-changed"].includes(mode) && <button onClick={retryCalibration}>Retry calibration</button>}
            </div>
            <small>Camera - {mode === "off" ? "Off" : mode === "ready" ? "Ready" : mode === "tracking" ? "Tracking" : mode === "preview" ? "Preview" : mode === "calibrate" ? "Calibrating" : "Needs attention"} | Microphone - {mic.status}</small>
            {mic.enabled && <small>Sound level - {mic.meterStatus}</small>}
            <small>Noise reduction is requested from the browser. Other voices and room sounds may still be heard.</small>
        </section>
    </main>;
}
