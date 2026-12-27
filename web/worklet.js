// Đổi âm thanh mic về PCM16 16 kHz một kênh, mỗi khung 512 mẫu (32 ms).
// Lọc thông thấp bằng sinc có cửa sổ trước khi giảm mẫu, để âm trên 8 kHz không gập xuống vùng tiếng nói.

const OUT_RATE = 16000;
const FRAME = 512;
const PHASES = 256;
const ZEROS = 12;

class MicProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = sampleRate / OUT_RATE;
    const cutoff = Math.min(1, 1 / this.step) * 0.92;
    this.half = Math.ceil(ZEROS / cutoff);
    const taps = 2 * this.half;
    this.table = Array.from({ length: PHASES + 1 }, (_, p) => {
      const row = new Float32Array(taps);
      let sum = 0;
      for (let k = 0; k < taps; k++) {
        const x = k - this.half + 1 - p / PHASES;
        const w = Math.abs(x) >= this.half ? 0 : 0.5 + 0.5 * Math.cos((Math.PI * x) / this.half);
        const a = Math.PI * x * cutoff;
        row[k] = w * (Math.abs(a) < 1e-9 ? 1 : Math.sin(a) / a);
        sum += row[k];
      }
      return row.map((v) => v / sum);
    });
    this.buffer = new Float32Array(taps); // im lặng ban đầu
    this.pos = this.half - 1;
    this.frame = new Int16Array(FRAME);
    this.filled = 0;
  }

  process(inputs) {
    const input = inputs[0]?.[0];
    if (!input) return true;
    const buf = new Float32Array(this.buffer.length + input.length);
    buf.set(this.buffer);
    buf.set(input, this.buffer.length);

    while (Math.floor(this.pos) + this.half < buf.length) {
      const base = Math.floor(this.pos);
      const row = this.table[Math.round((this.pos - base) * PHASES)];
      let v = 0;
      for (let k = 0, i = base - this.half + 1; k < row.length; k++, i++) v += row[k] * buf[i];
      this.frame[this.filled++] = Math.max(-1, Math.min(1, v)) * 32767;
      if (this.filled === FRAME) {
        this.port.postMessage(this.frame.buffer, [this.frame.buffer]);
        this.frame = new Int16Array(FRAME);
        this.filled = 0;
      }
      this.pos += this.step;
    }
    const drop = Math.max(0, Math.floor(this.pos) - this.half + 1);
    this.buffer = buf.slice(drop);
    this.pos -= drop;
    return true;
  }
}

registerProcessor("mic", MicProcessor);
