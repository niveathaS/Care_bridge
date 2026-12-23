/* global AudioWorkletProcessor, registerProcessor, sampleRate */
// Measures digital RMS over half-second windows. No samples leave the audio graph.
class LevelProcessor extends AudioWorkletProcessor {
    constructor() {
        super();
        this.energy = 0;
        this.count = 0;
    }

    process(inputs) {
        const channels = inputs[0];
        if (!channels?.length) return true;
        for (const channel of channels) {
            for (const sample of channel) {
                this.energy += sample * sample;
                this.count++;
            }
        }
        if (this.count >= sampleRate * 0.5 * channels.length) {
            const rms = Math.sqrt(this.energy / this.count);
            const dbfs = Math.max(-100, Math.min(0, 20 * Math.log10(Math.max(rms, 1e-5))));
            this.port.postMessage(dbfs);
            this.energy = 0;
            this.count = 0;
        }
        return true;
    }
}

registerProcessor("carebridge-level-processor", LevelProcessor);
