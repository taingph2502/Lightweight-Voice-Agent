const $ = (id) => document.getElementById(id);
const STATES = {
  offline: "Mất kết nối, đang thử lại…",
  idle: "Sẵn sàng",
  listening: "Đang nghe…",
  thinking: "Đang nghĩ…",
  speaking: "Đang nói…",
};
const SERVICES = { asr: "nghe", rag: "tài liệu", llm: "trả lời", tts: "đọc" };
const ECHO_TAIL_MS = 250; // chờ tiếng loa tắt hẳn rồi mới báo máy chủ mở mic lại

let ctx; // AudioContext, chỉ tạo sau một thao tác chạm
let ws;
let state = "offline";
let turn = 0;
let minTurn = 0; // bỏ mọi thứ thuộc lượt cũ hơn
let muted = false; // từ lúc bấm Dừng tới khi máy chủ xác nhận
let mic = null; // { stream, node, analyser }
let retry = 500;
let reconnectTimer;
let wakeLock;

// ---- phát âm thanh

const player = {
  sources: new Set(),
  next: 0,
  endedTurn: 0,
  analyser: null,

  play(rate, pcm) {
    const buffer = ctx.createBuffer(1, pcm.length, rate);
    const channel = buffer.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) channel[i] = pcm[i] / 32768;
    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(this.analyser);
    this.next = Math.max(this.next, ctx.currentTime + 0.03);
    source.start(this.next);
    this.next += buffer.duration;
    this.sources.add(source);
    source.onended = () => {
      this.sources.delete(source);
      this.report();
    };
  },

  report() {
    const done = this.endedTurn;
    if (!done || this.sources.size) return;
    this.endedTurn = 0;
    setTimeout(() => send({ type: "played", turn_id: done }), ECHO_TAIL_MS);
  },

  flush() {
    for (const source of this.sources) {
      source.onended = null;
      source.stop();
      source.disconnect();
    }
    this.sources.clear();
    this.next = 0;
    this.endedTurn = 0;
  },
};

async function openAudio() {
  if (!ctx) {
    ctx = new AudioContext();
    player.analyser = ctx.createAnalyser();
    player.analyser.connect(ctx.destination);
    // Điện thoại tạm dừng âm thanh khi có cuộc gọi hoặc khi chuyển ứng dụng.
    ctx.onstatechange = () => {
      if (ctx.state !== "running" && mic) $("state").textContent = "Âm thanh bị tạm dừng, chạm để tiếp tục";
      else setState(state);
    };
  }
  await ctx.resume();
}

// ---- mic

async function micOn() {
  if (!navigator.mediaDevices?.getUserMedia) {
    return showError("Trình duyệt chỉ cho dùng mic trên localhost hoặc HTTPS.");
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    await ctx.audioWorklet.addModule("/static/worklet.js");
    const source = ctx.createMediaStreamSource(stream);
    const node = new AudioWorkletNode(ctx, "mic", { numberOfOutputs: 0, channelCount: 1, channelCountMode: "explicit" });
    const analyser = ctx.createAnalyser();
    source.connect(analyser);
    source.connect(node);
    node.port.onmessage = (e) => {
      if (state === "listening" && ws?.readyState === WebSocket.OPEN) ws.send(e.data);
    };
    stream.getAudioTracks()[0].onended = () => {
      micOff();
      showError("Mic đã bị ngắt. Kiểm tra thiết bị rồi bật lại.");
    };
    mic = { stream, source, node, analyser };
    keepAwake();
    send({ type: "start" });
  } catch (e) {
    showError(e.name === "NotAllowedError"
      ? "Trình duyệt đang chặn mic. Hãy cho phép mic cho trang này rồi bật lại."
      : `Không mở được mic (${e.name}).`);
  }
  showMic();
}

function micOff() {
  if (!mic) return;
  mic.stream.getTracks().forEach((t) => t.stop());
  mic.source.disconnect();
  mic.node.port.onmessage = null;
  mic = null;
  wakeLock?.release();
  wakeLock = null;
  send({ type: "mic_off" });
  showMic();
}

// Màn hình tắt thì điện thoại ngắt mic, nên giữ sáng trong lúc bật mic.
async function keepAwake() {
  try {
    wakeLock = await navigator.wakeLock?.request("screen");
  } catch {
    wakeLock = null; // pin yếu hoặc trình duyệt không cho; vẫn dùng được
  }
}

function showMic() {
  $("mic").setAttribute("aria-pressed", String(!!mic));
  $("mic").textContent = mic ? "Tắt mic" : "Bật mic";
}

// ---- kết nối

function send(msg) {
  if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
}

function connect() {
  clearTimeout(reconnectTimer);
  ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  ws.binaryType = "arraybuffer";
  ws.onopen = () => {
    retry = 500;
    if (turn) add("timing", "Đã nối lại. Trợ lý không còn nhớ các câu trước đó.");
    turn = minTurn = 0; // phiên mới đếm lượt lại từ đầu
    muted = false;
    setState("idle");
    send({ type: "mode", mode: $("mode").value });
    if (mic) send({ type: "start" });
  };
  ws.onmessage = (e) => (typeof e.data === "string" ? onMessage(JSON.parse(e.data)) : onAudio(e.data));
  ws.onclose = () => {
    player.flush();
    setState("offline");
    reconnectTimer = setTimeout(connect, retry);
    retry = Math.min(retry * 2, 8000);
  };
}

function onAudio(data) {
  const [id, rate] = new Uint32Array(data, 0, 2);
  if (muted || id < minTurn || !ctx) return;
  player.play(rate, new Int16Array(data, 8));
}

function onMessage(msg) {
  if (msg.type === "stopped") {
    muted = false;
    minTurn = msg.turn_id + 1;
    return;
  }
  if (muted || (msg.type !== "state" && msg.turn_id < minTurn)) return;
  switch (msg.type) {
    case "state":
      if (msg.turn_id > turn) player.flush();
      turn = msg.turn_id;
      setState(msg.state);
      break;
    case "speech":
      $("state").textContent = "Đang nghe bạn nói…";
      break;
    case "transcript":
      add("user", msg.text);
      break;
    case "token":
      appendToken(msg.turn_id, msg.text);
      break;
    case "audio_end":
      player.endedTurn = msg.turn_id;
      player.report();
      break;
    case "sources":
      add("source", `Nguồn: ${msg.items.map((s) => `${s.file} (${s.heading})`).join("; ")}`);
      break;
    case "timing":
      showTiming(msg);
      break;
    case "error":
      showError(msg.message);
      break;
  }
}

// ---- hiển thị

function setState(next) {
  state = next;
  document.body.dataset.state = next;
  $("state").textContent = STATES[next];
  $("stop").disabled = next !== "thinking" && next !== "speaking";
}

function add(cls, text) {
  const el = document.createElement("p");
  el.className = cls;
  el.textContent = text;
  $("log").append(el);
  $("log").scrollTop = $("log").scrollHeight;
  return el;
}

const answer = { turn: 0, raw: "", el: null };
function appendToken(id, text) {
  if (answer.turn !== id || !answer.el) Object.assign(answer, { turn: id, raw: "", el: add("bot", "") });
  answer.raw += text;
  answer.el.textContent = answer.raw.replace(/`|\*\*/g, "").trimStart();
  $("log").scrollTop = $("log").scrollHeight;
}

function showTiming({ ms, vad_wait_ms }) {
  if (ms.first_audio === undefined) return;
  const s = (v) => `${(v / 1000).toFixed(2).replace(".", ",")} giây`;
  const waited = vad_wait_ms ? `, gồm ${s(vad_wait_ms)} chờ hết câu` : "";
  add("timing", `Có tiếng sau khoảng ${s(ms.first_audio + vad_wait_ms)}${waited}`);
}

function showError(message) {
  add("error", message);
}

let healthTimer;
async function checkHealth() {
  clearTimeout(healthTimer);
  const el = $("health");
  try {
    const { services } = await (await fetch("/health")).json();
    const bad = Object.entries(services).filter(([, s]) => !s.ok || s.warning);
    el.className = bad.length ? "bad" : "";
    el.textContent = bad.length
      ? bad.map(([k, s]) => `Phần ${SERVICES[k]}: ${s.warning ?? s.detail}`).join(". ")
      : "Các dịch vụ đã sẵn sàng";
  } catch {
    el.className = "bad";
    el.textContent = "Không gọi được máy chủ. Kiểm tra cửa sổ đang chạy agent.server.";
  }
  healthTimer = setTimeout(checkHealth, el.className ? 3000 : 15000); // hỏng thì hỏi lại dày hơn
}

function drawWave() {
  requestAnimationFrame(drawWave);
  const canvas = $("wave");
  const g = canvas.getContext("2d");
  const w = (canvas.width = canvas.clientWidth * devicePixelRatio);
  const h = (canvas.height = canvas.clientHeight * devicePixelRatio);
  const analyser = state === "speaking" ? player.analyser : state === "listening" ? mic?.analyser : null;
  const data = new Float32Array(1024);
  analyser?.getFloatTimeDomainData(data);
  g.strokeStyle = getComputedStyle(canvas).color;
  g.lineWidth = 1.5 * devicePixelRatio;
  g.beginPath();
  for (let i = 0; i < data.length; i += 4) {
    g.lineTo((i / data.length) * w, h / 2 - Math.max(-1, Math.min(1, data[i] * 2)) * (h / 2 - 2));
  }
  g.stroke();
}

// ---- thao tác

$("mic").onclick = async () => {
  await openAudio();
  if (mic) micOff();
  else await micOn();
};
$("stop").onclick = () => {
  muted = true;
  player.flush();
  if (answer.turn === turn) answer.el?.classList.add("stopped");
  send({ type: "stop" });
};
$("form").onsubmit = async (e) => {
  e.preventDefault();
  const text = $("text").value.trim();
  if (!text || ws?.readyState !== WebSocket.OPEN) return;
  $("text").value = "";
  minTurn = turn + 1;
  player.flush();
  send({ type: "text", text });
  await openAudio();
};
$("mode").onchange = () => send({ type: "mode", mode: $("mode").value });

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "visible") return;
  if (ws.readyState === WebSocket.CLOSED) connect();
  ctx?.resume();
  if (mic) keepAwake(); // hệ điều hành tự bỏ khóa khi trang bị ẩn
});
document.addEventListener("pointerdown", () => {
  if (ctx && ctx.state !== "running") ctx.resume();
});

connect();
checkHealth();
drawWave();
