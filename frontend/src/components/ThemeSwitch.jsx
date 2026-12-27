import "./ThemeSwitch.css";

function SunIcon() {
    return <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42" />
    </svg>;
}

function MoonIcon() {
    return <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        <path d="M20.2 15.2A8.4 8.4 0 0 1 8.8 3.8 8.5 8.5 0 1 0 20.2 15.2Z" />
    </svg>;
}

export default function ThemeSwitch({ theme, onChange }) {
    const isDark = theme === "dark";
    return <div className="theme-switch" role="group" aria-label="Color theme">
        <button type="button" className={`theme-switch-toggle${isDark ? " is-dark" : " is-light"}`}
            role="switch" aria-checked={isDark}
            aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
            title={isDark ? "Dark theme - switch to light" : "Light theme - switch to dark"}
            onClick={() => onChange(isDark ? "light" : "dark")}>
            {isDark ? <MoonIcon /> : <SunIcon />}
        </button>
    </div>;
}
