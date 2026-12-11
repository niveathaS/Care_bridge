import React, { useState } from "react";

function Login({ onLogin }) {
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
        <div className="login-page">

            {/* Brand */}
            <header className="login-brand">
                <div className="brand-icon">✚</div>
                <span>CARE<span className="brand-highlight">BRIDGE</span></span>
            </header>

            <main className="login-layout">

                {/* Left section */}
                <section className="login-intro">
                    <span className="intro-tag">
                        INTELLIGENT PATIENT CARE
                    </span>

                    <h1>
                        Every Patient Has
                        <span> a Way to Be Heard.</span>
                    </h1>

                    <p>
                        Intelligent Patient Monitoring & Care Management.
                        Connecting patients, guardians and caregivers
                        through smarter, more compassionate care.
                    </p>

                    <div className="intro-footer">
                        <span className="status-dot"></span>
                        Connected Care. Better Outcomes.
                    </div>
                </section>

                {/* Right login card */}
                <section className="login-card">

                    <div className="login-heading">
                        <h2>Welcome Back!</h2>
                        <p>Sign in to access your care dashboard.</p>
                    </div>

                    <form onSubmit={handleLogin}>

                        <div className="form-group">
                            <label>Login as</label>
                            <select
                                value={role}
                                onChange={(e) => {
                                    setRole(e.target.value);
                                    setError("");
                                }}
                            >
                                <option value="guardian">Guardian</option>
                                <option value="nurse">Nurse</option>
                            </select>
                        </div>

                        <div className="form-group">
                            <label>Username</label>
                            <input
                                type="text"
                                placeholder="Enter your username"
                                value={username}
                                onChange={(e) => setUsername(e.target.value)}
                                required
                            />
                        </div>

                        <div className="form-group">
                            <label>Password</label>

                            <div className="password-field">
                                <input
                                    type={showPassword ? "text" : "password"}
                                    placeholder="Enter your password"
                                    value={password}
                                    onChange={(e) => setPassword(e.target.value)}
                                    required
                                />

                                <button
                                    type="button"
                                    className="show-password"
                                    onClick={() => setShowPassword(!showPassword)}
                                >
                                    {showPassword ? "Hide" : "Show"}
                                </button>
                            </div>
                        </div>

                        {error && (
                            <p className="login-error">{error}</p>
                        )}

                        <button type="submit" className="login-button">
                            Sign In
                            <span> →</span>
                        </button>

                    </form>

                    <div className="login-bottom">
                        Secure access for patients' care teams.
                    </div>

                </section>

            </main>

            <footer className="login-footer">
                © 2026 CAREBRIDGE | Intelligent Patient Care Platform
            </footer>

        </div>
    );
}

export default Login;