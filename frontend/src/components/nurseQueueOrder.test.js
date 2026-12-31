import test from "node:test";
import assert from "node:assert/strict";
import { buildNurseQueue } from "./nurseQueueOrder.js";

test("emergencies lead and other alerts are oldest first across sources", () => {
    const data = {
        requests: [
            { id: 1, need: "water", status: "pending", created: "2026-01-01T08:00:00Z" },
            { id: 2, need: "help", status: "acknowledged", created: "2026-01-01T10:00:00Z" },
            { id: 3, need: "help", status: "resolved", created: "2026-01-01T07:00:00Z" },
        ],
        face: [{ id: "f", acknowledged: 0, created: "2026-01-01T07:00:00Z" }],
        body: [{ id: "b", acknowledged: 1, resolved_at: "2026-01-01T07:00:00Z", created: "2026-01-01T06:00:00Z" }],
        noise: [{ id: "n", acknowledged: null, created: "2026-01-01T09:00:00Z" }],
    };
    assert.deepEqual(buildNurseQueue(data).map(x => x.key), ["request:2", "face:f", "request:1", "noise:n"]);
    data.requests[1].status = "resolved";
    assert.deepEqual(buildNurseQueue(data).map(x => x.key), ["face:f", "request:1", "noise:n"]);
});

test("acknowledged monitor alerts remain until resolved", () => {
    const data = { face: [{ id: "f", acknowledged: 1, created: "2026-01-01T07:00:00Z" }] };
    assert.equal(buildNurseQueue(data)[0].status, "acknowledged");
    data.face[0].resolved_at = "2026-01-01T08:00:00Z";
    assert.equal(buildNurseQueue(data).length, 0);
});

test("ties are stable and missing timestamps go last within their priority", () => {
    const queue = buildNurseQueue({
        requests: [{ id: 2, need: "water", status: "pending", created: "2026-01-01T00:00:00Z" },
            { id: 1, need: "water", status: "pending", created: "2026-01-01T00:00:00Z" }],
        face: [{ id: "unknown", acknowledged: false }],
    });
    assert.deepEqual(queue.map(x => x.key), ["request:1", "request:2", "face:unknown"]);
});

test("duplicate source records are shown once", () => {
    const request = { id: 1, need: "help", status: "pending", created: "2026-01-01T00:00:00Z" };
    assert.equal(buildNurseQueue({ requests: [request, request] }).length, 1);
});
