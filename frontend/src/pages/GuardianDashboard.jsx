
import React from "react";
import "./GuardianDashboard.css";

function GuardianDashboard({ onLogout }) {

    // Temporary sample patient data
    const patient = {
        name: "Arun Kumar",
        age: 65,
        bloodGroup: "O+",
        condition: "Under Observation",
        room: "Room 204",
        medicalHistory: "Hypertension",
    };

    return (
        <div className="guardian-dashboard">

            {/* Header */}
            <header className="guardian-header">
                <div className="guardian-brand">
                    <span className="guardian-logo">✚</span>
                    <h2>CAREBRIDGE</h2>
                </div>

                <div className="guardian-header-right">
                    <span>Guardian Portal</span>
                    <button onClick={onLogout}>Logout</button>
                </div>
            </header>

            {/* Main content */}
            <main className="guardian-main">

                <div className="guardian-welcome">
                    <div>
                        <h1>Welcome Back!</h1>
                        <p>Stay connected with your patient's care journey.</p>
                    </div>
                </div>

                {/* Patient profile */}
                <section className="guardian-section patient-profile">
                    <div className="section-heading">
                        <h2>Patient Profile</h2>
                        <span className="status-label">
                            {patient.condition}
                        </span>
                    </div>

                    <h3>{patient.name}</h3>

                    <div className="patient-details">
                        <p>Age: {patient.age} years</p>
                        <p>Blood Group: {patient.bloodGroup}</p>
                        <p>Room: {patient.room}</p>
                        <p>Medical History: {patient.medicalHistory}</p>
                    </div>
                </section>

                {/* Treatment and medication */}
                <div className="guardian-grid">

                    <section className="guardian-section">
                        <h2>Ongoing Treatment</h2>
                        <p>Current treatment plan and progress.</p>
                        <span className="section-link">
                            Treatment details will appear here.
                        </span>
                    </section>

                    <section className="guardian-section">
                        <h2>Medication Schedule</h2>
                        <p>Prescribed medicines and dosage timings.</p>
                        <span className="section-link">
                            Medication details will appear here.
                        </span>
                    </section>

                    <section className="guardian-section">
                        <h2>Emergency Alerts</h2>
                        <p>No active alerts.</p>
                    </section>

                    <section className="guardian-section">
                        <h2>Care Team</h2>
                        <p>Assigned nurse and doctor information.</p>
                    </section>

                </div>

                {/* Recent updates */}
                <section className="guardian-section recent-updates">
                    <h2>Recent Care Updates</h2>
                    <p>Updates and notes shared by the assigned nurse will appear here.</p>
                </section>

            </main>
        </div>
    );
}

export default GuardianDashboard;
