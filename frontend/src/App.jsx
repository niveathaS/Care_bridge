
import React, { useState } from "react";
import Login from "./pages/Login";
import GuardianDashboard from "./pages/GuardianDashboard";
import NurseDashboard from "./pages/NurseDashboard";
import "./App.css";

function App() {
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