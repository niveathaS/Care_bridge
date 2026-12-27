import { useEffect, useRef, useState } from "react";
import { mediaApi, waitForIce } from "./liveMedia";
import "./LivePatientMedia.css";

export default function LivePatientMedia({ patientId }) {
    const [session, setSession] = useState(null);
    const [message, setMessage] = useState("");
    const [listening, setListening] = useState(false);
    const [busy, setBusy] = useState(false);
    const [thresholdMessage, setThresholdMessage] = useState("");
    const audio = useRef(null);
    const connection = useRef(null);

    function closeConnection() {
        const current = connection.current;
        connection.current = null;
        if (!current) return;
        current.peer.close();
        mediaApi("/care/live/sessions/" + current.sessionId + "/disconnect", { peer_id: current.peerId }).catch(() => {});
        if (audio.current) audio.current.srcObject = null;
    }

    useEffect(() => {
        let active = true, timer;
        async function poll() {
            try {
                const data = await mediaApi("/care/live/patients/" + patientId + "/status");
                if (active) setSession(data.active ? data : null);
            } catch {
                if (active) { setSession(null); setMessage("Live media status unavailable."); }
            } finally {
                if (active) timer = setTimeout(poll, 2000);
            }
        }
        poll();
        return () => { active = false; clearTimeout(timer); closeConnection(); };
    }, [patientId]);

    useEffect(() => {
        if (connection.current && (connection.current.sessionId !== session?.session_id || !session?.microphone_enabled)) {
            closeConnection();
            setListening(false);
            setBusy(false);
        }
    }, [session?.session_id, session?.microphone_enabled]);

    async function listen() {
        if (!session || busy) return;
        setBusy(true);
        setMessage("Waiting for the patient microphone.");
        try {
            const peer = new RTCPeerConnection({ iceServers: [] });
            const peerId = crypto.randomUUID();
            const sessionId = session.session_id;
            const current = { peer, peerId, sessionId };
            connection.current = current;
            peer.addTransceiver("audio", { direction: "recvonly" });
            peer.ontrack = event => {
                if (connection.current !== current || !audio.current) return;
                audio.current.srcObject = event.streams[0] || new MediaStream([event.track]);
                audio.current.play().catch(() => setMessage("Press play on the audio control."));
                setListening(true);
                setMessage("Live audio connected.");
            };
            peer.onconnectionstatechange = () => {
                if (connection.current === current && ["failed", "disconnected"].includes(peer.connectionState)) {
                    setMessage("Audio connection interrupted. Try listening again.");
                    closeConnection(); setListening(false); setBusy(false);
                }
            };
            await peer.setLocalDescription(await peer.createOffer());
            await waitForIce(peer);
            if (connection.current !== current) return;
            await mediaApi("/care/live/sessions/" + sessionId + "/offer", { peer_id: peerId, description: {
                type: peer.localDescription.type, sdp: peer.localDescription.sdp,
            } });
            for (let i = 0; i < 30 && connection.current === current; i++) {
                const answer = await mediaApi("/care/live/sessions/" + sessionId + "/answer");
                if (answer.peer_id !== peerId) throw new Error("Another listening session replaced this one.");
                if (answer.description) {
                    await peer.setRemoteDescription(answer.description);
                    setBusy(false);
                    return;
                }
                await new Promise(resolve => setTimeout(resolve, 1000));
            }
            if (connection.current === current) throw new Error("Enable the microphone on the patient screen, then try again.");
        } catch (error) {
            closeConnection();
            setListening(false);
            setBusy(false);
            setMessage(error.message || "Audio unavailable.");
        }
    }

    async function saveThreshold(event) {
        event.preventDefault();
        if (!session) return;
        const dbfs = Number(new FormData(event.currentTarget).get("threshold"));
        try {
            await mediaApi("/care/live/sessions/" + session.session_id + "/noise-threshold", { dbfs });
            setThresholdMessage("Threshold saved for this session.");
        } catch { setThresholdMessage("Could not save the threshold."); }
    }

    function stopListening() {
        closeConnection(); setListening(false); setBusy(false); setMessage("Listening stopped.");
    }

    return <section className="live-patient-media" aria-label="Live patient media">
        <div className="live-media-heading">
            <div><span className="workspace-eyebrow">Patient observation</span><h2>Live room media</h2></div>
            <span className="live-media-badge">{session ? "Session active" : "Not connected"}</span>
        </div>
        <div className="live-video-frame">
            {session?.has_frame
                ? <img src={"/care/live/sessions/" + session.session_id + "/video"} alt="Live patient camera feed" />
                : <p>{session ? "Waiting for the camera image." : "Start the camera on this patient's communication screen."}</p>}
        </div>
        <div className="live-audio-controls">
            <button type="button" className="workspace-button" disabled={!session?.microphone_enabled || busy} onClick={listening ? stopListening : listen}>
                {listening ? "Stop listening" : busy ? "Connecting audio..." : "Listen to patient"}
            </button>
            {busy && <button type="button" className="workspace-button" onClick={stopListening}>Cancel</button>}
            <audio ref={audio} controls aria-label="Live patient audio" />
        </div>
        <p role="status">{message || (session?.microphone_enabled ? "Microphone ready. Select Listen to patient." : "Enable the microphone on the patient screen to listen.")}</p>
        {session && <div className="live-level-controls">
            <strong>Microphone level</strong>
            <span>{session.noise?.monitoring ? session.noise.level_dbfs + " dBFS" : "Level monitor not receiving samples"}</span>
            <form onSubmit={saveThreshold} key={session.session_id + ":" + session.noise?.threshold_dbfs}>
                <label>Alert threshold (dBFS)
                    <input name="threshold" type="number" min="-45" max="-6" step="1" required
                        defaultValue={session.noise?.threshold_dbfs ?? -20} />
                </label>
                <button type="submit" className="workspace-button">Save threshold</button>
            </form>
            <small>Alert after {session.noise?.hold_seconds ?? 1.5}s above threshold. Digital level, not calibrated room dB.</small>
            {thresholdMessage && <span role="status">{thresholdMessage}</span>}
        </div>}
        <small>Development feed. Background noise may still be audible.</small>
    </section>;
}
