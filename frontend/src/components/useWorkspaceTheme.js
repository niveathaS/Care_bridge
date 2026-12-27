import { useEffect, useState } from "react";

const storageKey = "carebridge-theme";
function readTheme(defaultTheme = "light") {
    try { const saved = localStorage.getItem(storageKey); return saved === "dark" || saved === "light" ? saved : defaultTheme; }
    catch { return defaultTheme; }
}

export function useWorkspaceTheme(defaultTheme = "light") {
    const [theme, setTheme] = useState(() => readTheme(defaultTheme));
    useEffect(() => {
        const sync = event => { if (event.key === storageKey) setTheme(readTheme(defaultTheme)); };
        window.addEventListener("storage", sync);
        return () => window.removeEventListener("storage", sync);
    }, [defaultTheme]);
    function changeTheme(next) {
        setTheme(next);
        try { localStorage.setItem(storageKey, next); } catch { /* Storage may be unavailable. */ }
    }
    return [theme, changeTheme];
}

