import levelProcessorUrl from "./levelProcessor.js?url&no-inline";
import { apiFetch } from "./api";
import { useCallback, useEffect, useRef, useState } from "react";

export async function mediaApi(path, body) {
    const response = await apiFetch(path, body === undefined ? {} : {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(typeof data.detail === "string" ? data.detail : "Media request failed.");
    }
    return response.json();
}

export function waitForIce(peer) {
    if (peer.iceGatheringState === "complete") return Promise.resolve();
    return new Promise(resolve => {
        const finish = () => {
            clearTimeout(timer);
            peer.removeEventListener("icegatheringstatechange", changed);
            resolve();
        };
        const changed = () => { if (peer.iceGatheringState === "complete") finish(); };
        const timer = setTimeout(finish, 8000);
        peer.addEventListener("icegatheringstatechange", changed);
        changed();
    });
}

export function usePatientMicrophone(sessionId) {
    const streamRef = useRef(null);
    const contextRef = useRef(null);
    const [meterStatus, setMeterStatus] = useState("Off");
    const generation = useRef(0);
    const [stream, setStream] = useState(null);
    const [status, setStatus] = useState("Off");

    const stop = useCallback(() => {
        generation.current += 1;
        streamRef.current?.getTracks().forEach(track => track.stop());
        streamRef.current = null;
        contextRef.current?.close().catch(() => {});
        contextRef.current = null;
        setMeterStatus("Off");
        setStream(null);
        setStatus("Off");
        if (sessionId) mediaApi("/care/live/sessions/" + sessionId + "/microphone", { enabled: false }).catch(() => {});
    }, [sessionId]);

    async function start() {
        if (!sessionId || streamRef.current) return;
        const run = ++generation.current;
        setStatus("Requesting microphone permission");
        try {
            if (!navigator.mediaDevices?.getUserMedia) throw new Error("Microphone requires localhost or HTTPS.");
            const AudioContextClass = window.AudioContext || window.webkitAudioContext;
            if (AudioContextClass) {
                contextRef.current = new AudioContextClass();
                contextRef.current.resume().catch(() => {});
            } else {
                setMeterStatus("Level monitoring unavailable in this browser");
            }
            const input = await navigator.mediaDevices.getUserMedia({ audio: {
                noiseSuppression: true, echoCancellation: true, autoGainControl: true,
            }, video: false });
            if (run !== generation.current) {
                input.getTracks().forEach(track => track.stop());
                return;
            }
            try {
                await mediaApi("/care/live/sessions/" + sessionId + "/microphone", { enabled: true });
            } catch (error) {
                input.getTracks().forEach(track => track.stop());
                throw error;
            }
            if (run !== generation.current) {
                input.getTracks().forEach(track => track.stop());
                return;
            }
            streamRef.current = input;
            setStream(input);
            const settings = input.getAudioTracks()[0]?.getSettings();
            setStatus(settings?.noiseSuppression === false
                ? "On - noise suppression unavailable" : "On - noise reduction requested");
        } catch (error) {
            if (run === generation.current) {
                contextRef.current?.close().catch(() => {});
                contextRef.current = null;
                setStatus(error.message || "Microphone unavailable.");
            }
        }
    }

    useEffect(() => {
        return () => {
            generation.current += 1;
            streamRef.current?.getTracks().forEach(track => track.stop());
            streamRef.current = null;
            contextRef.current?.close().catch(() => {});
            contextRef.current = null;
        };
    }, []);

    useEffect(() => {
        if (!sessionId || !stream) return;
        const context = contextRef.current;
        if (!context) return;
        let active = true, source, meter, silence, sending = false;
        async function connectMeter() {
            try {
                if (!context.audioWorklet) throw new Error();
                await context.audioWorklet.addModule(levelProcessorUrl);
                if (!active) return;
                source = context.createMediaStreamSource(stream);
                meter = new AudioWorkletNode(context, "carebridge-level-processor");
                silence = context.createGain();
                silence.gain.value = 0;
                meter.port.onmessage = async event => {
                    if (!active || sending || !Number.isFinite(event.data)) return;
                    sending = true;
                    try {
                        await mediaApi("/care/live/sessions/" + sessionId + "/levels", { dbfs: event.data });
                        if (active) setMeterStatus("Monitoring digital level");
                    } catch {
                        if (active) setMeterStatus("Level monitoring interrupted");
                    } finally { sending = false; }
                };
                source.connect(meter);
                meter.connect(silence);
                silence.connect(context.destination);
                if (context.state !== "running") setMeterStatus("Paused - audio processing is suspended");
            } catch {
                if (active) setMeterStatus("Level monitoring unavailable in this browser");
            }
        }
        connectMeter();
        return () => {
            active = false;
            if (meter) { meter.port.onmessage = null; meter.port.close(); meter.disconnect(); }
            source?.disconnect();
            silence?.disconnect();
        };
    }, [sessionId, stream]);

    useEffect(() => {
        if (!sessionId || !stream) return;
        let active = true, peer = null, peerId = null, timer;
        const base = "/care/live/sessions/" + sessionId;
        async function poll() {
            try {
                const offer = await mediaApi(base + "/offer");
                if (!active) return;
                if (!offer.description) {
                    peer?.close();
                    peer = null;
                    peerId = null;
                } else if (offer.peer_id !== peerId) {
                    peer?.close();
                    peer = new RTCPeerConnection({ iceServers: [] });
                    peerId = offer.peer_id;
                    const current = peer;
                    await current.setRemoteDescription(offer.description);
                    stream.getAudioTracks().forEach(track => current.addTrack(track, stream));
                    await current.setLocalDescription(await current.createAnswer());
                    await waitForIce(current);
                    if (!active || current.signalingState === "closed") return;
                    await mediaApi(base + "/answer", { peer_id: peerId, description: {
                        type: current.localDescription.type, sdp: current.localDescription.sdp,
                    } });
                }
            } catch {
                peer?.close();
                peer = null;
                peerId = null;
            } finally {
                if (active) timer = setTimeout(poll, 1000);
            }
        }
        poll();
        return () => { active = false; clearTimeout(timer); peer?.close(); };
    }, [sessionId, stream]);

    return { start, stop, status, meterStatus, enabled: Boolean(stream) };
}
