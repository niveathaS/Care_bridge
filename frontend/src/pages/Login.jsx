import { useState } from "react";
import ThemeSwitch from "../components/ThemeSwitch";
import { useWorkspaceTheme } from "../components/useWorkspaceTheme";
import "./Login.css";

function Login({ onLogin }) {
    const [theme, setTheme] = useWorkspaceTheme("dark");
    const [role, setRole] = useState("nurse");
    const [username, setUsername] = useState("");
    const [busy, setBusy] = useState(false);
    const [password, setPassword] = useState("");
    const [showPassword, setShowPassword] = useState(false);
    const [error, setError] = useState("");

    async function handleLogin(event) {
        event.preventDefault();
        if (busy) return;
        setBusy(true);
        setError("");
        const form = new URLSearchParams();
        form.set("username", username.trim());
        form.set("password", password);
        try {
            const response = await fetch("/login", {
                method: "POST",
                headers: { "Content-Type": "application/x-www-form-urlencoded" },
                body: form,
            });
            const result = await response.json().catch(() => ({}));
            if (!response.ok) throw new Error(response.status === 401 ? "Username or password is incorrect." : result.detail || "The backend could not complete sign-in.");
            if (!result.access_token || result.user?.role !== role) throw new Error("This account does not match the selected workspace.");
            onLogin(result);
        } catch (problem) {
            setError(problem instanceof TypeError ? "Could not connect to the backend. Start the FastAPI server and try again." : problem.message || "Sign-in failed. Try again.");
        } finally {
            setBusy(false);
        }
    }

    return <div className="login-page portal-login" data-theme={theme}>
        <header className="portal-header">
            <div className="portal-brand">
                <img className="portal-mark" src="/images/carebridge-brand-mark.png" alt="" aria-hidden="true" />
                <div><strong>CareBridge</strong>
                    <span className="portal-tagline"><span>HEAL</span><i aria-hidden="true">·</i><span>CONNECT</span><i aria-hidden="true">·</i><span>THRIVE</span></span>
                </div>
            </div>
            <ThemeSwitch theme={theme} onChange={setTheme} />
        </header>
        <main className="portal-layout">
            <section className="portal-intro">
                <span className="portal-kicker"><span /> Patient care workspace</span>
                <h1>Every patient deserves a way to be heard.</h1>
                <p>Connect patients, nurses and guardians through a shared communication workspace.</p>
                <div className="portal-art">
                    <img className="care-illustration" src="/images/nurse-holding-patient-hand.jpg"
                        alt="A nurse gently holding an older patient's hand" />
                </div>
                <div className="portal-intro-caption">
                    <span className="portal-caption-mark" aria-hidden="true">
                        <svg viewBox="0 0 24 24" fill="currentColor" width="24" height="24">
                            <circle cx="9" cy="8" r="3"/><circle cx="17" cy="7" r="2.5"/>
                            <path d="M2 20c0-4 3-7 7-7s7 3 7 7H2zm14-8c4 0 6 3 6 7h-4c0-3-1-5-3-7z"/>
                        </svg>
                    </span>
                    <div><strong>Connected care</strong><span>Patient communication and care team updates</span></div>
                </div>
            </section>
            <section className="portal-card" aria-labelledby="portal-signin-title">
                <div className="portal-card-heading">
                    <span className="portal-kicker">Care team access</span>
                    <h2 id="portal-signin-title">Sign in</h2>
                    <p>Choose your workspace to continue.</p>
                </div>
                <form onSubmit={handleLogin}>
                    <div className="portal-field">
                        <label htmlFor="portal-role">Workspace</label>
                        <select id="portal-role" value={role} onChange={event => {
                            setRole(event.target.value); setError(""); setPassword(""); setUsername("");
                        }}>
                            <option value="nurse">Nurse</option>
                            <option value="guardian">Patient / guardian</option>
                        </select>
                    </div>
                    <div className="portal-field">
                        <label htmlFor="portal-username">Username</label>
                        <input id="portal-username" autoComplete="username" placeholder={role === "nurse" ? "nurse01" : "guardian01"}
                            value={username} onChange={event => setUsername(event.target.value)} required />
                    </div>
                    <div className="portal-field">
                        <label htmlFor="portal-password">Password</label>
                        <div className="portal-password">
                            <input id="portal-password" type={showPassword ? "text" : "password"}
                                autoComplete="current-password" placeholder="Enter your password"
                                value={password} onChange={event => setPassword(event.target.value)} required />
                            <button type="button" onClick={() => setShowPassword(!showPassword)}
                                aria-label={showPassword ? "Hide password" : "Show password"}>
                                {showPassword ? "Hide" : "Show"}
                            </button>
                        </div>
                    </div>
                    {error && <p className="portal-error" role="alert">{error}</p>}
                    <button className="portal-submit" type="submit" disabled={busy}>{busy ? "Connecting…" : "Sign in"} <span aria-hidden="true">→</span></button>
                </form>
                <div className="portal-patient-link">
                    <a href="?patient=1" className="portal-communication-link">
                        <img src="/images/patient-communication.jpg" alt="" />
                        <span>Patient Communication</span><span aria-hidden="true">↗</span>
                    </a>
                </div>
            </section>
        </main>
        <footer className="portal-footer">CareBridge · Patient care workspace</footer>
    </div>;
}

export default Login;



