const SESSION_KEY = "carebridge.session";

export function readAuthSession() {
    try {
        const value = sessionStorage.getItem(SESSION_KEY);
        if (!value) return null;
        const session = JSON.parse(value);
        return session?.access_token && session?.user?.role ? session : null;
    } catch {
        return null;
    }
}

export function saveAuthSession(session) {
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
}

export function clearAuthSession() {
    sessionStorage.removeItem(SESSION_KEY);
}

export async function apiFetch(path, options = {}) {
    const headers = new Headers(options.headers || {});
    const session = readAuthSession();
    if (session?.access_token) headers.set("Authorization", `Bearer ${session.access_token}`);
    const response = await fetch(path, { ...options, headers });
    if (response.status === 401 && session?.access_token) {
        window.dispatchEvent(new Event("carebridge-session-expired"));
    }
    return response;
}