import test from "node:test";
import assert from "node:assert/strict";
import { cancelBeepSequence, findNewNurseAlerts, repeatAudioThreeTimes } from "../src/components/nurseAlertEvents.js";

test("detects only newly arrived pending emergency help requests", () => {
    const result = findNewNurseAlerts(new Set(["old"]), new Set(), [
        { id: "old", need: "help", status: "pending" },
        { id: "new", need: "help", status: "pending" },
        { id: "resolved", need: "help", status: "resolved" },
        { id: "water", need: "water", status: "pending" },
    ], []);
    assert.equal(result.newRequests, 1);
    assert.deepEqual(result.requestIds, new Set(["old", "new"]));
});

test("detects a new face alert once and exposes CHECK NOW urgency", () => {
    const existing = [{ id: "face-1", level: "CHECK NOW", acknowledged: false }];
    const baseline = findNewNurseAlerts(new Set(), new Set(), [], existing);
    assert.equal(baseline.newFaces.length, 1);
    const next = findNewNurseAlerts(baseline.requestIds, baseline.faceIds, [], [
        ...existing,
        { id: "face-2", level: "CHECK NOW", acknowledged: false },
        { id: "face-3", level: "CHECK SOON", acknowledged: true },
    ]);
    assert.deepEqual(next.newFaces.map(row => row.id), ["face-2"]);
    assert.equal(next.newFaces.some(row => row.level === "CHECK NOW"), true);
});

test("repeats the supplied audio three times and cancels remaining plays on acknowledgement", () => {
    let next = 0;
    const scheduled = new Map();
    const schedule = (callback, delay) => {
        const id = ++next;
        scheduled.set(id, { callback, delay, cancelled: false });
        return id;
    };
    const cancel = id => { if (scheduled.has(id)) scheduled.get(id).cancelled = true; };
    const audio = {
        currentTime: 0,
        played: 0,
        listeners: new Set(),
        addEventListener(_name, callback) { this.listeners.add(callback); },
        removeEventListener(_name, callback) { this.listeners.delete(callback); },
        play() { this.played += 1; return Promise.resolve(); },
        pause() {},
        end() { for (const listener of this.listeners) listener(); },
    };
    const sequences = new Map();
    sequences.set("face:one", repeatAudioThreeTimes(audio, schedule, cancel));
    assert.equal(audio.played, 1);
    audio.end();
    assert.equal([...scheduled.values()][0].delay, 250);
    [...scheduled.values()][0].callback();
    assert.equal(audio.played, 2);
    assert.equal(cancelBeepSequence(sequences, "face:one"), true);
    assert.equal([...scheduled.values()].filter(timer => timer.cancelled).length, 1);
    audio.end();
    assert.equal(audio.played, 2);
});
