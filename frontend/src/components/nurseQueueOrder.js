import { needById } from "./communicationNeeds.js";

export function buildNurseQueue({ requests = [], face = [], body = [], noise = [] }) {
    const queue = [];
    const seen = new Set();
    function add(kind, row, title, detail, emergency = false, status = "pending") {
        const key = kind + ":" + row.id;
        if (seen.has(key)) return;
        seen.add(key);
        queue.push({
            key: kind + ":" + row.id, kind, row, title, detail, emergency, status,
            created: row.created,
            patient: row.name || row.patient_code || "Patient not assigned",
            room: row.room && row.room !== "Not assigned" ? "Room " + row.room : "Room not assigned",
        });
    }
    for (const row of requests) {
        if (row.status === "resolved") continue;
        const label = needById[row.need]?.label || row.need;
        add("request", row, row.need === "help" ? "Emergency request" : label,
            "Patient communication request", row.need === "help", row.status);
    }
    for (const row of face) {
        if (!row.resolved_at) add("face", row, "Face monitor · " + row.level,
            String(row.reason || "Observation").replaceAll("_", " "), false, row.acknowledged ? "acknowledged" : "pending");
    }
    for (const row of body) {
        if (!row.resolved_at) add("body", row, "Breathing & movement · " + row.level,
            String(row.reason || "Observation").replaceAll("_", " "), false, row.acknowledged ? "acknowledged" : "pending");
    }
    for (const row of noise) {
        if (!row.resolved_at) add("noise", row, "Microphone level alert",
            "Elevated digital audio level · " + row.level + " dBFS", false, row.acknowledged ? "acknowledged" : "pending");
    }
    const timestamp = value => {
        const parsed = Date.parse(value);
        return Number.isFinite(parsed) ? parsed : Infinity;
    };
    return queue.sort((a, b) => Number(b.emergency) - Number(a.emergency)
        || timestamp(a.created) - timestamp(b.created)
        || a.key.localeCompare(b.key, undefined, { numeric: true }));
}
