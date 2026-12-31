import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch } from "./api";

const sources = ["requests", "face", "body", "noise"];
const empty = { data: { requests: [], face: [], body: [], noise: [] }, errors: {}, loaded: false, updated: null, patients: [], operations: null, monitors: null, overview: null };

export function useNurseDashboard() {
    const [snapshot, setSnapshot] = useState(empty);
    const inFlight = useRef(null);
    const refresh = useCallback(async (force = false) => {
        if (inFlight.current) {
            if (!force) return false;
            inFlight.current.abort();
        }
        const controller = new AbortController();
        inFlight.current = controller;
        const timeout = setTimeout(() => controller.abort(), 10000);
        try {
            const response = await apiFetch("/care/nurse-operations/dashboard", { signal: controller.signal });
            if (!response.ok) throw new Error();
            const result = await response.json();
            if (!result.queue || !result.errors || !result.updated) throw new Error();
            if (inFlight.current !== controller) return false;
            setSnapshot(previous => {
                const errors = { ...result.errors };
                const data = { ...previous.data };
                for (const key of sources) {
                    if (!Array.isArray(result.queue[key])) errors[key] = true;
                    if (!errors[key]) data[key] = result.queue[key];
                }
                return { data, errors, loaded: true, updated: new Date(result.updated),
                    operations: errors.operations ? previous.operations : result.operations,
                    patients: errors.patients ? previous.patients : result.patients,
                    monitors: result.monitors, overview: result.overview, dailyReport: result.daily_report };
            });
            return true;
        } catch {
            if (inFlight.current === controller) {
                setSnapshot(previous => ({ ...previous, loaded: true, overview: null,
                    errors: Object.fromEntries([...sources, "dashboard", "operations", "patients"].map(key => [key, true])) }));
            }
            return false;
        } finally {
            clearTimeout(timeout);
            if (inFlight.current === controller) inFlight.current = null;
        }
    }, []);
    useEffect(() => {
        const initial = setTimeout(refresh, 0);
        const timer = setInterval(refresh, 3000);
        return () => { clearTimeout(initial); clearInterval(timer); inFlight.current?.abort(); inFlight.current = null; };
    }, [refresh]);
    return { snapshot, refresh };
}
