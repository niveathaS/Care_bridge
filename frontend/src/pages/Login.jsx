import { useState } from "react";
import CareIllustration from "../components/CareIllustration";
import ThemeSwitch from "../components/ThemeSwitch";
import { useWorkspaceTheme } from "../components/useWorkspaceTheme";
import "./Login.css";

function Login({ onLogin }) {
    const [theme, setTheme] = useWorkspaceTheme();
    const [username, setUsername] = useState("");
    const [password, setPassword] = useState("");
    const [role, setRole] = useState("guardian");
    const [showPassword, setShowPassword] = useState(false);
    const [error, setError] = useState("");

    const handleLogin = (e) => {
        e.preventDefault();

        const users = {
            guardian: {
                username: "guardian01",
                password: "guard123",
            },
            nurse: {
                username: "nurse01",
                password: "nurse123",
            },
        };

        const selectedUser = users[role];

        if (
            username === selectedUser.username &&
            password === selectedUser.password
        ) {
            setError("");
            onLogin(role);
        } else {
            setError("Invalid username or password");
        }
    };

    return (
        <div className="login-page portal-login" data-theme={theme}>
            <header className="portal-header">
                <div className="portal-brand">
                    <span className="portal-mark" aria-hidden="true">
                        <svg viewBox="0 0 24 24" width="25" height="25" fill="currentColor">
                            <path d="M9 3h6v6h6v6h-6v6H9v-6H3V9h6z" />
                        </svg>
                    </span>
                    <div><strong>CareBridge</strong><span>Care workspace</span></div>
                </div>
                <ThemeSwitch theme={theme} onChange={setTheme} />
            </header>

            <main className="portal-layout">
                <section className="portal-intro">
                    <span className="portal-kicker"><span /> Patient care workspace</span>
                    <h1>Every patient deserves a way to be heard.</h1>
                    <p>Connect patients, nurses and guardians through a shared communication workspace.</p>
                    <div className="portal-art"><CareIllustration /></div>
                    <div className="portal-intro-caption">
                        <span className="portal-caption-mark" aria-hidden="true">✚</span>
                        <div><strong>Connected care</strong><span>Patient communication and care team updates</span></div>
                    </div>
                </section>

                <section className="portal-card" aria-labelledby="portal-signin-title">
                    <div className="portal-card-heading">
                        <span className="portal-kicker">Care team access</span>
                        <h2 id="portal-signin-title">Sign in</h2>
                        <p>Choose your role to open your workspace.</p>
                    </div>
                    <form onSubmit={handleLogin}>
                        <fieldset className="portal-roles">
                            <legend>Role</legend>
                            <div className="portal-role-options">
                                {[["guardian", "Guardian"], ["nurse", "Nurse"]].map(([value, label]) =>
                                    <button type="button" key={value} aria-pressed={role === value}
                                        onClick={() => { setRole(value); setError(""); }}>
                                        {label}
                                    </button>
                                )}
                            </div>
                        </fieldset>
                        <div className="portal-field">
                            <label htmlFor="portal-username">Username</label>
                            <input id="portal-username" autoComplete="username" placeholder="Enter your username"
                                value={username} onChange={e => setUsername(e.target.value)} required />
                        </div>
                        <div className="portal-field">
                            <label htmlFor="portal-password">Password</label>
                            <div className="portal-password">
                                <input id="portal-password" type={showPassword ? "text" : "password"}
                                    autoComplete="current-password" placeholder="Enter your password"
                                    value={password} onChange={e => setPassword(e.target.value)} required />
                                <button type="button" onClick={() => setShowPassword(!showPassword)}
                                    aria-label={showPassword ? "Hide password" : "Show password"}>
                                    {showPassword ? "Hide" : "Show"}
                                </button>
                            </div>
                        </div>
                        {error && <p className="portal-error" role="alert">{error}</p>}
                        <button className="portal-submit" type="submit">Sign in <span aria-hidden="true">→</span></button>
                    </form>
                    <div className="portal-patient-link">
                        <span>Patient workspace</span>
                        <a href="?patient=1" target="_blank" rel="noreferrer">Open patient communication <span aria-hidden="true">↗</span></a>
                    </div>
                </section>
            </main>
            <footer className="portal-footer">CareBridge · Patient care workspace</footer>
        </div>
    );
}

export default Login;