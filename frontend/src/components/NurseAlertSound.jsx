import { useEffect, useRef, useState } from "react";
import { cancelBeepSequence, findNewNurseAlerts, repeatAudioThreeTimes } from "./nurseAlertEvents";
import "./NurseAlertSound.css";

export default function NurseAlertSound() {
    const [enabled, setEnabled] = useState(false);
    const [message, setMessage] = useState("Sound is off");
    const seenRequests = useRef(null);
    const seenFaceAlerts = useRef(null);
    const queued = useRef({ requests: 0, faces: 0, urgentFace: false });
    const pendingKeys = useRef(new Map());
    const sequences = useRef(new Map());

    function startSequence(key, urgent = false) {
        if (sequences.current.has(key)) return;
        const audio = new Audio("/sounds/face-alert.mp3");
        audio.preload = "auto";
        audio.volume = urgent ? 1 : 0.85;
        const stop = repeatAudioThreeTimes(audio, setTimeout, clearTimeout,
            () => sequences.current.delete(key));
        sequences.current.set(key, stop);
    }

    useEffect(() => {
        let active = true;
        let inFlight = false;
        async function poll() {
            if (inFlight) return;
            inFlight = true;
            try {
                const [requestResponse, faceResponse] = await Promise.all([
                    fetch("/care/requests"), fetch("/care/face-monitor/alerts"),
                ]);
                if (!requestResponse.ok || !faceResponse.ok) throw new Error();
                const [requests, faces] = await Promise.all([requestResponse.json(), faceResponse.json()]);
                if (!active) return;
                const currentPending = new Map();
                requests.filter(row => row.status === "pending" && row.need === "help")
                    .forEach(row => currentPending.set(`help:${row.id}`, false));
                faces.filter(row => !row.acknowledged)
                    .forEach(row => currentPending.set(`face:${row.id}`, row.level === "CHECK NOW"));
                for (const key of sequences.current.keys()) {
                    if (!currentPending.has(key)) cancelBeepSequence(sequences.current, key);
                }
                pendingKeys.current = currentPending;
                if (seenRequests.current === null || seenFaceAlerts.current === null) {
                    const initial = findNewNurseAlerts(new Set(), new Set(), requests, faces);
                    seenRequests.current = initial.requestIds;
                    seenFaceAlerts.current = initial.faceIds;
                    queued.current = {
                        requests: initial.requestIds.size,
                        faces: initial.faceIds.size,
                        urgentFace: faces.some(row => initial.faceIds.has(String(row.id)) && row.level === "CHECK NOW"),
                    };
                    if (queued.current.requests + queued.current.faces) {
                        setMessage(`${queued.current.requests + queued.current.faces} pending alert${queued.current.requests + queued.current.faces === 1 ? "" : "s"} · enable sound to hear them`);
                    } else {
                        setMessage("Sound is off");
                    }
                    return;
                }
                const next = findNewNurseAlerts(seenRequests.current, seenFaceAlerts.current, requests, faces);
                const newRequests = next.newRequests;
                const newFaces = next.newFaces;
                const newRequestIds = [...next.requestIds].filter(id => !seenRequests.current.has(id));
                seenRequests.current = next.requestIds;
                seenFaceAlerts.current = next.faceIds;
                if (!enabled) {
                    const pendingFaces = faces.filter(row => !row.acknowledged);
                    queued.current = {
                        requests: next.requestIds.size,
                        faces: pendingFaces.length,
                        urgentFace: pendingFaces.some(row => row.level === "CHECK NOW"),
                    };
                    const count = queued.current.requests + queued.current.faces;
                    setMessage(count ? `${count} pending alert${count === 1 ? "" : "s"} · enable sound to hear them` : "Sound is off");
                }
                if (!newRequests && !newFaces.length) return;
                if (enabled) {
                    for (const id of newRequestIds) startSequence(`help:${id}`, false);
                    for (const row of newFaces) startSequence(`face:${row.id}`, row.level === "CHECK NOW");
                    queued.current = { requests: 0, faces: 0, urgentFace: false };
                }
            } catch {
                if (active) setMessage(enabled ? "Sound on · Alert connection interrupted" : "Alert connection interrupted");
            } finally {
                inFlight = false;
            }
        }
        poll();
        const timer = setInterval(poll, 1500);
        return () => { active = false; clearInterval(timer); };
    }, [enabled]);

    async function enableSound() {
        if (typeof window.Audio !== "function") {
            setMessage("Audio alerts are not supported in this browser");
            return;
        }
        try {
            setEnabled(true);
            for (const [key, urgent] of pendingKeys.current) startSequence(key, urgent);
            queued.current = { requests: 0, faces: 0, urgentFace: false };
            setMessage("Sound on · New face alerts and help requests will beep");
        } catch {
            setMessage("Could not enable alert sound. Check browser audio settings.");
        }
    }

    useEffect(() => {
        const activeSequences = sequences.current;
        function onAcknowledged(event) {
            const prefix = event.detail?.kind === "face" ? "face" : "help";
            cancelBeepSequence(activeSequences, `${prefix}:${event.detail?.id}`);
        }
        window.addEventListener("carebridge-alert-acknowledged", onAcknowledged);
        return () => {
            window.removeEventListener("carebridge-alert-acknowledged", onAcknowledged);
            for (const key of activeSequences.keys()) cancelBeepSequence(activeSequences, key);
        };
    }, []);

    return <section className="nurse-alert-sound" aria-label="Nurse alert sounds">
        <div><strong>Audible nurse alerts</strong><span role="status">{message}</span></div>
        <button type="button" className="workspace-button" onClick={enableSound} disabled={enabled}>
            {enabled ? "Sound enabled" : "Enable alert sound"}
        </button>
    </section>;
}
