export function findNewNurseAlerts(previousRequestIds, previousFaceIds, requests, faceAlerts) {
    const pendingRequests = requests.filter(row => row.status === "pending" && row.need === "help");
    const pendingFaces = faceAlerts.filter(row => !row.acknowledged);
    const requestIds = new Set(pendingRequests.map(row => String(row.id)));
    const faceIds = new Set(pendingFaces.map(row => String(row.id)));
    return {
        requestIds,
        faceIds,
        newRequests: [...requestIds].filter(id => !previousRequestIds.has(id)).length,
        newFaces: pendingFaces.filter(row => !previousFaceIds.has(String(row.id))),
    };
}

export function repeatAudioThreeTimes(audio, schedule, cancel, complete = () => {}) {
    let played = 0;
    let timer = null;
    let stopped = false;
    const finish = () => {
        if (stopped) return;
        played += 1;
        if (played === 3) {
            complete();
            return;
        }
        timer = schedule(() => {
            if (stopped) return;
            audio.currentTime = 0;
            Promise.resolve(audio.play()).catch(() => complete());
        }, 250);
    };
    audio.addEventListener("ended", finish);
    Promise.resolve(audio.play()).catch(() => complete());
    return () => {
        stopped = true;
        if (timer !== null) cancel(timer);
        audio.removeEventListener("ended", finish);
        audio.pause();
        audio.currentTime = 0;
    };
}

export function cancelBeepSequence(sequences, key) {
    const cancel = sequences.get(key);
    if (!cancel) return false;
    cancel();
    sequences.delete(key);
    return true;
}
