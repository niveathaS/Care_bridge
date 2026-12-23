# CareBridge development package

This is a reconstructed local development version. It supports a patient communication board, local webcam calibration, gaze selection and confirmation, and saved nurse requests. It uses synthetic patient records and is not ready for clinical deployment.

Run backend from its folder using the Python virtual environment and requirements.txt plus requirements-local-extra.txt. Run npm.cmd ci and npm.cmd run dev in frontend. Open http://localhost:5173 and select Open patient communication. Log in as the demo nurse in another tab. Stop the camera when finished.

The camera runs on the backend computer. Calibration needs a caregiver. The nurse feed displays requests and allows acknowledgement and resolution. Live gaze accuracy has not been validated.
