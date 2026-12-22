import { useEffect, useState } from "react";

const storageKey = "carebridge-theme";
function readTheme() {
    try { return localStorage.getItem(storageKey) === "dark" ? "dark" : "light"; }
    catch { return "light"; }
}

export function useWorkspaceTheme() {
    const [theme, setTheme] = useState(readTheme);
    useEffect(() => {
        const sync = event => { if (event.key === storageKey) setTheme(readTheme()); };
        window.addEventListener("storage", sync);
        return () => window.removeEventListener("storage", sync);
    }, []);
    function changeTheme(next) {
        setTheme(next);
        try { localStorage.setItem(storageKey, next); } catch { /* Storage may be unavailable. */ }
    }
    return [theme, changeTheme];
}
