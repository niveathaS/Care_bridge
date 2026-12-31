import "./ThemeSwitch.css";

function SunIcon() {
    return <svg viewBox="0 0 32 32" aria-hidden="true" focusable="false">
        <circle cx="16" cy="16" r="6" fill="currentColor" stroke="none" />
        <path d="M16 2v4m0 20v4M2 16h4m20 0h4M6 6l3 3m14 14 3 3M6 26l3-3M23 9l3-3" />
    </svg>;
}

function MoonIcon() {
    return <svg viewBox="0 0 32 32" aria-hidden="true" focusable="false">
        <path d="M22 23A11 11 0 0 1 10 7a11 11 0 1 0 12 16Z" fill="currentColor" stroke="none" />
        <path d="M23 3 24 6 27 7 24 8 23 11 22 8 19 7 22 6Z M28 13.5 28.75 15.75 31 16.5 28.75 17.25 28 19.5 27.25 17.25 25 16.5 27.25 15.75Z" fill="currentColor" stroke="none" />
    </svg>;
}

export default function ThemeSwitch({ theme, onChange }) {
    const isDark = theme === "dark";
    return <div className="theme-switch" role="group" aria-label="Color theme">
        <button type="button" className={`theme-switch-toggle ${isDark ? "is-dark" : "is-light"}`}
            role="switch" aria-checked={isDark}
            aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
            title={isDark ? "Switch to light theme" : "Switch to dark theme"}
            onClick={() => onChange(isDark ? "light" : "dark")}>
            <span className="theme-switch-knob">{isDark ? <MoonIcon /> : <SunIcon />}</span>
        </button>
    </div>;
}