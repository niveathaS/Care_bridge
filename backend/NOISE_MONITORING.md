# Microphone level review

The patient workspace measures digital microphone RMS in half-second windows while the microphone is enabled. The browser sends only level summaries to the local backend. The existing live-audio connection can separately play audio to a nurse who chooses Listen to patient.

The default development threshold is -20 dBFS for 1.5 seconds. Select the patient in the nurse portal to change the threshold for the active session. A level at least 4 dB below the threshold for one second re-arms the monitor. A sustained event creates one review entry until re-armed. Acknowledging an entry does not re-arm it.

dBFS measures level relative to digital full scale. It is not an acoustic dB SPL or dBA reading. Microphone gain, distance, browser processing and other sounds affect it. The monitor cannot establish who made a sound or what a patient is feeling. Browser suspension or a lost connection can interrupt monitoring. The nurse panel indicates when samples are not arriving.

This is a local development feature using sample patients. Thresholds and alert workflows require independent clinical evaluation before any hospital use. Use approved nurse-call systems for urgent care. An acoustic sound-level measurement would require appropriate calibrated equipment.
