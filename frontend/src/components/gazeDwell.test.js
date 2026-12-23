import test from "node:test";
import assert from "node:assert/strict";
import { advanceDwell, confirmationArm, emptyDwell, gazeZone } from "./gazeDwell.js";

test("six fixed choices and confirmation have separate areas", () => {
    assert.equal(gazeZone([.1667, .25], "choose"), "need0");
    assert.equal(gazeZone([.5, .25], "choose"), "need1");
    assert.equal(gazeZone([.8333, .25], "choose"), "need2");
    assert.equal(gazeZone([.8333, .75], "choose"), "need5");
    assert.equal(gazeZone([.28, .5], "confirm"), "confirm");
    assert.equal(gazeZone([.72, .5], "confirm"), "cancel");
    assert.equal(gazeZone([.5, .5], "choose"), "");
});

test("holds need fresh continuous frames and reset on uncertainty", () => {
    let dwell = advanceDwell(emptyDwell(), "need0", 100);
    for (let time = 200; time <= 2600; time += 100) dwell = advanceDwell(dwell, "need0", time);
    assert.equal(dwell.fraction, 1);
    assert.equal(advanceDwell(dwell, "need0", 2600).fraction, 1);
    dwell = advanceDwell(dwell, "", null);
    assert.equal(dwell.fraction, 0);
    dwell = advanceDwell(dwell, "need0", 3000);
    assert.equal(advanceDwell(dwell, "need0", 4000).fraction, 0);
    dwell = advanceDwell(emptyDwell(), "confirm", 3100);
    for (let time = 3200; time <= 5000; time += 100) dwell = advanceDwell(dwell, "confirm", time);
    assert.equal(dwell.fraction, 1);
});

test("edge entry is conservative and the two hold durations remain distinct", () => {
    assert.equal(gazeZone([.005, .25], "choose"), "");
    assert.equal(gazeZone([.333, .25], "choose"), "");
    let d = advanceDwell(emptyDwell(), "need0", 0);
    for (let t = 100; t <= 2400; t += 100) d = advanceDwell(d, "need0", t);
    d = advanceDwell(d, "need0", 2499);
    assert.ok(d.fraction < 1);
    assert.equal(advanceDwell(d, "need0", 2500).fraction, 1);
    d = advanceDwell(emptyDwell(), "confirm", 0);
    for (let t = 100; t <= 1800; t += 100) d = advanceDwell(d, "confirm", t);
    d = advanceDwell(d, "confirm", 1899);
    assert.ok(d.fraction < 1);
    assert.equal(advanceDwell(d, "confirm", 1900).fraction, 1);
});

test("brief uncertainty pauses progress and confirmation needs a fresh look", () => {
    let d = advanceDwell(emptyDwell(), "need0", 0);
    d = advanceDwell(d, "need0", 100);
    d = advanceDwell(d, "", 200);
    assert.equal(d.active, false);
    d = advanceDwell(d, "need0", 250);
    assert.equal(d.elapsed, 100);
    assert.equal(advanceDwell(d, "", 600).zone, "");
    let arm = { armed: false, since: null, last: null };
    arm = confirmationArm(arm, [.28, .5], 0);
    arm = confirmationArm(arm, [.28, .5], 500);
    assert.equal(arm.armed, false);
    arm = confirmationArm(arm, [.5, .5], 600);
    arm = confirmationArm(arm, [.5, .5], 800);
    assert.equal(arm.armed, true);
});
