import PatientAssist from './pages/PatientAssist';
import FaceMonitor from './pages/FaceMonitor';
import BodyMonitor from './pages/BodyMonitor';

import React, { useState } from "react";
import Login from "./pages/Login";
import GuardianDashboard from "./pages/GuardianDashboard";
import NurseDashboard from "./pages/NurseDashboard";
import "./App.css";
import "./pages/PortalPolish.css";

function App() {
  const query = new URLSearchParams(window.location.search);
  if (query.get("patient") === "1" && query.get("mode") === "face") return <FaceMonitor />;
  if (query.get("patient") === "1" && query.get("mode") === "body") return <BodyMonitor />;
  if (query.get("patient") === "1") return <PatientAssist />;
  const [userRole, setUserRole] = useState(null);

  const handleLogout = () => {
    setUserRole(null);
  };

  if (!userRole) {
    return <Login onLogin={setUserRole} />;
  }

  if (userRole === "guardian") {
    return <GuardianDashboard onLogout={handleLogout} />;
  }

  return <NurseDashboard onLogout={handleLogout} />;
}

export default App;



