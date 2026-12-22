import "./ThemeSwitch.css";

export default function ThemeSwitch({ theme, onChange }) {
    return <div className="theme-switch" role="group" aria-label="Color theme">
        <button type="button" aria-pressed={theme === "light"} onClick={() => onChange("light")}>Light</button>
        <button type="button" aria-pressed={theme === "dark"} onClick={() => onChange("dark")}>Dark</button>
    </div>;
}
