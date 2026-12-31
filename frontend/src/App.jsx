import PatientAssist from "./pages/PatientAssist";
import FaceMonitor from "./pages/FaceMonitor";
import BodyMonitor from "./pages/BodyMonitor";
import { useEffect, useState } from "react";
import Login from "./pages/Login";
import GuardianDashboard from "./pages/GuardianDashboard";
import NurseDashboard from "./pages/NurseDashboard";
import { clearAuthSession, readAuthSession, saveAuthSession } from "./components/api";
import "./App.css";
import "./pages/PortalPolish.css";

function App() {
  const [session, setSession] = useState(readAuthSession);
  useEffect(() => {
    function expire() {
      clearAuthSession();
      setSession(null);
    }
    window.addEventListener("carebridge-session-expired", expire);
    return () => window.removeEventListener("carebridge-session-expired", expire);
  }, []);

  const query = new URLSearchParams(window.location.search);
  if (query.get("patient") === "1" && query.get("mode") === "face") return <FaceMonitor />;
  if (query.get("patient") === "1" && query.get("mode") === "body") return <BodyMonitor />;
  if (query.get("patient") === "1") return <PatientAssist />;

  function handleLogin(result) {
    saveAuthSession(result);
    setSession(result);
  }
  function handleLogout() {
    clearAuthSession();
    setSession(null);
  }

  if (!session) return <Login onLogin={handleLogin} />;
  if (session.user.role === "guardian") return <GuardianDashboard onLogout={handleLogout} />;
  if (session.user.role === "nurse") return <NurseDashboard onLogout={handleLogout} />;
  clearAuthSession();
  return <Login onLogin={handleLogin} />;
}

export default App;