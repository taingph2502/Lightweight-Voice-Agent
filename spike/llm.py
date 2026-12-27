import json, re, sys, time, urllib.request as u
sys.stdout.reconfigure(encoding="utf8")
DOC = """[bao_hanh.md] Máy in tầng hai là HP LaserJet M404, mua ngày 15/3/2025, bảo hành 24 tháng. Máy in tầng ba là Canon LBP226, bảo hành 12 tháng, mua ngày 1/6/2026. Khi hỏng, gọi anh Minh số nội bộ 204.
[wifi.md] Mạng khách tên là Guest-5G, mật khẩu đổi vào thứ Hai hằng tuần, hỏi lễ tân để lấy. Nhân viên dùng mạng Office, đăng nhập bằng tài khoản công ty.
[docker.md] Để chạy dịch vụ, mở terminal rồi gõ docker compose up -d. Xem log bằng docker compose logs -f. Cổng mặc định là 8080, đổi trong file .env."""
SYS = "Bạn là trợ lý giọng nói tiếng Việt. Trả lời bằng tiếng Việt, tự nhiên, tối đa hai câu ngắn, không dùng markdown hay danh sách."
RAG = SYS + " Chỉ dùng thông tin trong TÀI LIỆU. Nếu tài liệu không có thông tin, nói: Tôi không tìm thấy trong tài liệu.\n\nTÀI LIỆU:\n" + DOC
Q = [(RAG, q) for q in ["Máy in ở tầng hai bảo hành đến khi nào?", "Máy in hỏng thì gọi ai?", "Mật khẩu wifi khách lấy ở đâu?", "Làm sao xem log của dịch vụ?", "Muốn đổi cổng thì sửa ở đâu?", "Máy in tầng ba hiệu gì?", "Nhân viên đăng nhập mạng nào?", "Lệnh để chạy dịch vụ là gì?",
     "Máy chiếu phòng họp bảo hành bao lâu?", "Số điện thoại của giám đốc là gì?", "Dịch vụ dùng cơ sở dữ liệu nào?", "Căn tin mở cửa lúc mấy giờ?"]] + \
    [(SYS, q) for q in ["Vì sao trời có màu xanh?", "Thủ đô của Úc là thành phố nào?", "Git và GitHub khác nhau thế nào?", "Gợi ý cho tôi một món ăn tối đơn giản.", "Mười hai nhân mười lăm bằng bao nhiêu?", "Tóm tắt truyện Tấm Cám trong hai câu.", "Hôm nay tôi hơi mệt, nên làm gì?", "RAM và ổ cứng khác nhau ra sao?"]]
def chat(model, sysm, q, ctx=4096):
    b = dict(model=model, think=False, stream=True, keep_alive="5m", options=dict(temperature=0, num_ctx=ctx, num_predict=150), messages=[dict(role="system", content=sysm), dict(role="user", content=q)])
    t0 = time.perf_counter(); tt = ts = None; txt = ""; last = {}
    for line in u.urlopen(u.Request("http://127.0.0.1:11434/api/chat", json.dumps(b).encode()), timeout=120):
        last = json.loads(line); c = last["message"]["content"]
        if c and tt is None: tt = time.perf_counter() - t0
        txt += c
        if ts is None and re.search(r"[.!?](\s|$)", txt): ts = time.perf_counter() - t0
    tot = time.perf_counter() - t0
    return txt.strip(), tt or tot, ts or tot, last["eval_count"] / (last["eval_duration"] / 1e9)
if __name__ == "__main__":
    import statistics as st
    for m in sys.argv[1:]:
        chat(m, RAG, "xin chào")
        ps = json.loads(u.urlopen("http://127.0.0.1:11434/api/ps").read())["models"]
        for p in ps: print("##", p["name"], f"tong {p['size']/2**30:.2f} GiB, tren GPU {p["size_vram"]/2**30:.2f} GiB", flush=True)
        R = []
        for x in (Q[::3] if "Qwen3.5" in m else Q): R.append(chat(m, *x)); print(f"- [{'RAG' if x[0] is RAG else 'chung'}] {x[1]} ({R[-1][2]:.1f}s)\n    {R[-1][0]}", flush=True)
        print(f"## {m}: chu dau p50 {st.median(r[1] for r in R):.2f}s | cau dau p50 {st.median(r[2] for r in R):.2f}s max {max(r[2] for r in R):.2f}s | {st.median(r[3] for r in R):.0f} tok/s")
        u.urlopen(u.Request("http://127.0.0.1:11434/api/generate", json.dumps(dict(model=m, keep_alive=0)).encode())).read()
