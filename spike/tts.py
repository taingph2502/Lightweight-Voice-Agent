"""TTS qua Wyoming: thoi gian den am thanh dau tien, RTF; luu wav; roi do ca chuoi."""
import asyncio, io, json, re, sys, time, wave, statistics as st, threading, urllib.request as u
import numpy as np, sherpa_onnx
from wyoming.client import AsyncTcpClient
from wyoming.tts import Synthesize, SynthesizeVoice
from llm import RAG
sys.stdout.reconfigure(encoding="utf8")
async def say(text, voice=None):
    async with AsyncTcpClient("127.0.0.1", 10300) as c:
        t0 = time.perf_counter(); await c.write_event(Synthesize(text=text, voice=SynthesizeVoice(name=voice) if voice else None).event()); first = None; pcm = b""; rate = 22050
        while True:
            e = await asyncio.wait_for(c.read_event(), 40)
            if e is None: break
            if e.type == "error": raise RuntimeError(e.data)
            if e.type == "audio-chunk":
                first = first or time.perf_counter() - t0; pcm += e.payload; rate = e.data["rate"]
            if e.type == "audio-stop": break
        return first, time.perf_counter() - t0, len(pcm) / 2 / rate, pcm, rate
def save(f, pcm, r):
    w = wave.open(f, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(r); w.writeframes(pcm); w.close()
S = ["Dạ, tôi nghe đây.", "Máy in tầng hai bảo hành đến ngày 15/3/2027.", "Khi hỏng, bạn gọi anh Minh, số nội bộ 204 nhé.", "Bạn xem log bằng lệnh docker compose logs.", "Tổng cộng là 1.250.000 đồng, giảm 15%.", "Nhiệt độ ngoài trời đang là 32 độ C, độ ẩm 80%.", "Git là công cụ quản lý phiên bản, còn GitHub là nơi lưu trữ mã nguồn trên mạng.", "Tôi không tìm thấy thông tin này trong tài liệu."]
QS = ["Máy in ở tầng hai bảo hành đến khi nào?", "Máy in hỏng thì gọi ai?", "Mật khẩu wifi khách lấy ở đâu?", "Làm sao xem log của dịch vụ docker?", "Muốn đổi cổng của server thì sửa file nào?", "Máy chiếu phòng họp bảo hành bao lâu?"]
def llm(q):
    b = dict(model="qwen3:1.7b", think=False, stream=True, options=dict(temperature=0, num_ctx=4096, num_predict=120), messages=[dict(role="system", content=RAG), dict(role="user", content=q)])
    t0 = time.perf_counter(); s = ""
    r = u.urlopen(u.Request("http://127.0.0.1:11434/api/chat", json.dumps(b).encode()), timeout=60)
    for l in r:
        s += json.loads(l)["message"]["content"]
        if re.search(r"[.!?](\s|$)", s): break
    r.close(); return s.strip(), time.perf_counter() - t0
async def main():
    await say("Xin chào.")
    R = []
    for i, s in enumerate(S):
        r = await say(s); R.append(r); save(f"results/tts_{i}.wav", r[3], r[4])
        print(f"{r[0]*1000:5.0f}ms dau | {r[1]*1000:5.0f}ms tong | {r[2]:.1f}s am thanh | {s}", flush=True)
    print(f"TTS: am dau p50 {st.median(r[0] for r in R)*1000:.0f}ms max {max(r[0] for r in R)*1000:.0f}ms, RTF {sum(r[1] for r in R)/sum(r[2] for r in R):.3f}")
    rec = sherpa_onnx.OfflineRecognizer.from_transducer(encoder="models/b/encoder.int8.onnx", decoder="models/b/decoder.int8.onnx", joiner="models/b/joiner.int8.onnx", tokens="models/b/tokens.txt", num_threads=4, decoding_method="modified_beam_search")
    llm("xin chào"); T = []
    for q in QS:
        a = await say(q, "thanh-phuong-viettel"); x = np.concatenate([np.frombuffer(a[3], "<i2").astype("float32") / 32768, np.zeros(a[4] // 2, "float32")])
        t0 = time.perf_counter(); s = rec.create_stream(); s.accept_waveform(a[4], x); rec.decode_stream(s); h = s.result.text.strip(); ta = time.perf_counter() - t0
        ans, tl = llm(h); f = (await say(ans))[0]; T.append((ta, tl, f))
        print(f"\nNoi : {q}\nNghe: {h}\nDap : {ans}\n  ASR {ta*1000:.0f} + LLM {tl*1000:.0f} + TTS {f*1000:.0f} = {(ta+tl+f)*1000:.0f}ms", flush=True)
    print(f"\nCA CHUOI (chua gom cho im lang VAD): p50 {st.median(map(sum,T))*1000:.0f}ms, max {max(map(sum,T))*1000:.0f}ms")
asyncio.run(main())
