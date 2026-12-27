export const emptyDwell = () => ({ zone: "", last: null, hitAt: null, elapsed: 0,
    fraction: 0, active: false, pending: "", pendingSince: null });

export const REQUEST_DWELL_MS = 2500;
export const CONFIRM_DWELL_MS = 1900;

export function gazeZone(point, step) {
    if (!Array.isArray(point) || point.length !== 2 || !point.every(Number.isFinite)) return "";
    const [x, y] = point;
    const regions = step === "choose" ? Array.from({ length: 6 }, (_, i) => {
        const col = i % 3, row = Math.floor(i / 3);
        return ["need" + i, (col + .04) / 3, (col + .96) / 3,
            (row + .05) / 2, (row + .95) / 2];
    }) : step === "confirm" ? [
        ["confirm", .12, .44, .38, .62], ["cancel", .56, .88, .38, .62],
    ] : [];
    for (const [name, x0, x1, y0, y1] of regions) {
        if (x >= x0 && x <= x1 && y >= y0 && y <= y1) return name;
    }
    return "";
}

// Only fresh camera frames add time. Brief uncertain frames pause the hold.
export function advanceDwell(previous, zone, frameTime) {
    if (!Number.isFinite(frameTime)) return emptyDwell();
    if (previous.last !== null && (frameTime < previous.last || frameTime - previous.last > 750)) {
        previous = emptyDwell();
    }
    if (!zone) {
        if (previous.hitAt === null || frameTime - previous.hitAt > 300) return emptyDwell();
        return { ...previous, last: frameTime, active: false, pending: "", pendingSince: null };
    }
    if (previous.zone && previous.zone !== zone) {
        const since = previous.pending === zone ? previous.pendingSince : frameTime;
        if (frameTime - since < 120) return { ...previous, last: frameTime, active: false,
            pending: zone, pendingSince: since };
    }
    if (previous.zone !== zone) return { zone, last: frameTime, hitAt: frameTime,
        elapsed: 0, fraction: 0, active: true, pending: "", pendingSince: null };
    const required = zone.startsWith("need") ? REQUEST_DWELL_MS : CONFIRM_DWELL_MS;
    const elapsed = previous.elapsed + (previous.active && previous.last !== null
        ? Math.max(0, Math.min(250, frameTime - previous.last)) : 0);
    return { zone, last: frameTime, hitAt: frameTime, elapsed, fraction: Math.min(1, elapsed / required),
        active: true, pending: "", pendingSince: null };
}

// Require a fresh look away from both buttons before confirmation can begin.
export function confirmationArm(previous, point, frameTime) {
    const reset = { armed: false, since: null, last: null };
    if (!Number.isFinite(frameTime)) return reset;
    if (previous.armed) {
        const visible = Array.isArray(point) && point.every(Number.isFinite);
        if (!visible) {
            const lostSince = previous.lostSince ?? frameTime;
            return frameTime < lostSince || frameTime - lostSince >= 300
                ? reset : { ...previous, lostSince };
        }
        return previous.lostSince != null && frameTime - previous.lostSince >= 300
            ? reset : { ...previous, lostSince: null };
    }
    if (!Number.isFinite(frameTime) || !Array.isArray(point) || !point.every(Number.isFinite)
        || gazeZone(point, "confirm")) return { armed: false, since: null, last: null };
    const since = previous.since === null || previous.last === null || frameTime < previous.last
        || frameTime - previous.last > 750 ? frameTime : previous.since;
    return { armed: frameTime - since >= 150, since, last: frameTime };
}
