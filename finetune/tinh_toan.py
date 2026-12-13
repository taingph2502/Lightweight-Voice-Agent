"""Sinh câu hỏi tính toán trên quy chế của các công ty hư cấu.

Các con số được bốc ngẫu nhiên nên khác luật thật: model phải đọc quy chế trong prompt rồi tính, không thể trả lời
bằng trí nhớ. Nhờ vậy cũng không lộ cách tính của các câu nhiều bước trong bộ đánh giá.
"""

import random
from collections.abc import Callable
from dataclasses import dataclass

DIGITS = "không một hai ba bốn năm sáu bảy tám chín".split()
COMPANIES = ("An Phát", "Bình Minh", "Hoàng Gia", "Sao Mai", "Đại Lộc", "Tân Tiến", "Thiên Long", "Hải Âu",
             "Phú Cường", "Việt Hưng", "Nam Thành", "Kim Sơn")


@dataclass(frozen=True)
class Sum:
    ten: str  # tên điều khoản
    dieu: str  # nội dung điều khoản
    hoi: str
    dap: str


def words(n: int) -> str:
    """Số từ 0 tới 999 đọc bằng chữ, theo giọng miền Bắc."""
    if n >= 100:
        rest = n % 100
        return f"{DIGITS[n // 100]} trăm" + (f" lẻ {DIGITS[rest]}" if 0 < rest < 10 else f" {words(rest)}" if rest else "")
    if n < 10:
        return DIGITS[n]
    tens, unit = divmod(n, 10)
    head = "mười" if tens == 1 else f"{DIGITS[tens]} mươi"
    tail = {0: "", 1: " mốt" if tens > 1 else " một", 5: " lăm"}.get(unit, f" {DIGITS[unit]}")
    return head + tail


def number(x: float) -> str:
    """12.5 thành "12,5"; 1250 thành "1.250"."""
    x = round(x, 3)
    whole, _, part = f"{x:.3f}".partition(".")
    part = part.rstrip("0")
    return f"{int(whole):,}".replace(",", ".") + (f",{part}" if part else "")


def money(thousands: float) -> str:
    """Số tiền tính bằng nghìn đồng, viết gọn theo triệu khi từ một triệu trở lên."""
    return f"{number(thousands / 1000)} triệu đồng" if thousands >= 1000 else f"{number(thousands)} nghìn đồng"


def _say(rng: random.Random, n: int) -> str:
    return words(n) if rng.random() < 0.6 else str(n)


def loyalty(r: random.Random) -> Sum:
    rate, years, pay = r.choice([0.2, 0.25, 0.4, 0.6, 0.75, 1.5]), r.randint(2, 14), r.randint(6, 30)
    least = r.choice([1, 2])
    kind = r.choice(["trợ cấp chia tay", "thưởng gắn bó", "hỗ trợ thôi việc của công ty"])
    each = rate * pay
    return Sum(kind.capitalize(),
               f"1. Nhân viên làm việc từ đủ {least} năm trở lên được nhận {kind} khi nghỉ việc.\n"
               f"2. Mỗi năm làm việc được tính {number(rate)} tháng tiền lương.\n"
               f"3. Tiền được trả trong vòng {r.choice([7, 10, 20])} ngày kể từ ngày nghỉ việc.",
               r.choice([f"Lương tôi {_say(r, pay)} triệu, làm được {_say(r, years)} năm thì {kind} là bao nhiêu tiền?",
                         f"Tôi làm {_say(r, years)} năm, lương {_say(r, pay)} triệu, nghỉ việc thì nhận {kind} bao nhiêu?"]),
               f"Mỗi năm được {number(rate)} tháng lương, tức {number(each)} triệu đồng. "
               f"{years} năm thì được {number(each * years)} triệu đồng.")


def share(r: random.Random) -> Sum:
    pct, pay = r.choice([5, 8, 12, 15, 20, 35, 40, 45, 65, 70, 75, 80, 90]), r.randint(5, 40)
    other = r.choice([x for x in (10, 25, 55, 95) if x != pct])
    kind, alt = r.choice([("phụ cấp trách nhiệm", "phụ cấp đi lại"), ("tiền thưởng quý", "tiền thưởng sáng kiến"),
                          ("lương trong thời gian đào tạo", "lương trong thời gian chờ việc"),
                          ("phụ cấp công trường", "phụ cấp nhà ở"), ("mức tạm ứng tối đa", "mức hỗ trợ học phí")])
    first = f"{kind.capitalize()} bằng {pct}% tiền lương tháng."
    second = f"{alt.capitalize()} bằng {other}% tiền lương tháng."
    pair = [first, second]
    r.shuffle(pair)
    return Sum(r.choice(["Các khoản tính theo lương", "Tỷ lệ hưởng", "Chế độ tiền lương"]),
               f"1. {pair[0]}\n2. {pair[1]}",
               r.choice([f"Lương tháng {_say(r, pay)} triệu thì {kind} là bao nhiêu tiền?",
                         f"Tôi lương {_say(r, pay)} triệu, {kind} của tôi được bao nhiêu?"]),
               f"{kind.capitalize()} bằng {pct}% tiền lương. {pct}% của {pay} triệu là {money(pay * 10 * pct)}.")


def overtime(r: random.Random) -> Sum:
    rates = [r.choice([120, 130, 140, 160]), r.choice([180, 190, 210, 220]), r.choice([250, 260, 320, 350])]
    days = ["ngày thường", "ngày cuối tuần", "ngày hội của công ty"]
    i, hour, n = r.randrange(3), r.choice(range(30, 125, 5)), r.randint(2, 8)
    each = hour * rates[i] / 100
    return Sum("Tiền làm thêm giờ",
               "Tiền làm thêm mỗi giờ được tính theo lương giờ như sau:\n"
               + "\n".join(f"{x}) Vào {d}, bằng {p}%;" for x, d, p in zip("abc", days, rates, strict=True)),
               r.choice([f"Lương giờ {_say(r, hour)} nghìn, làm thêm {_say(r, n)} tiếng vào {days[i]} được bao nhiêu tiền?",
                         f"Tôi làm thêm {_say(r, n)} giờ {days[i]}, lương giờ {_say(r, hour)} nghìn thì được mấy đồng?"]),
               f"Vào {days[i]} mỗi giờ được {rates[i]}%, tức {money(each)}. {n} giờ được {money(each * n)}.")


def stacked(r: random.Random) -> Sum:
    base, extra = r.choice([110, 125, 135, 170]), r.choice([10, 15, 25, 40])
    hour, n = r.choice(range(40, 130, 10)), r.randint(2, 6)
    total = base + extra
    each = hour * total / 100
    return Sum("Làm thêm vào ca khuya",
               f"1. Làm thêm giờ được trả {base}% lương giờ.\n"
               f"2. Nếu giờ làm thêm rơi vào ca khuya thì được cộng thêm {extra}% lương giờ.",
               f"Lương giờ {_say(r, hour)} nghìn, làm thêm {_say(r, n)} tiếng vào ca khuya thì được bao nhiêu tiền?",
               f"Ca khuya được {base}% cộng {extra}% là {total}%, tức {money(each)} mỗi giờ. "
               f"{n} giờ được {money(each * n)}.")


def seniority(r: random.Random) -> Sum:
    base, step, years = r.choice([10, 11, 13, 15, 18]), r.choice([2, 3, 4, 6]), r.randint(3, 25)
    more = years // step
    kind = r.choice(["ngày nghỉ dưỡng", "ngày phép riêng của công ty", "ngày nghỉ gia đình"])
    if more:
        dap = (f"{years} năm có {more} lần đủ {step} năm nên được thêm {more} ngày. "
               f"Tổng cộng là {base} cộng {more}, bằng {base + more} ngày.")
    else:
        dap = f"Bạn chưa đủ {step} năm để được thêm ngày nào. Bạn được {base} ngày mỗi năm."
    return Sum(kind.capitalize(),
               f"1. Mỗi năm nhân viên có {base} {kind}.\n2. Cứ đủ {step} năm làm việc thì được thêm 1 ngày.",
               r.choice([f"Tôi làm {_say(r, years)} năm thì mỗi năm có bao nhiêu {kind}?",
                         f"Làm được {_say(r, years)} năm rồi thì được mấy {kind} một năm?"]), dap)


def threshold(r: random.Random) -> Sum:
    first, start, step, top = r.choice([10, 12, 18]), r.choice([20, 30, 35, 50]), r.choice([1.5, 2, 3, 4]), 90
    years = first + r.randint(1, 8)
    extra = years - first
    total = min(top, start + extra * step)
    return Sum("Quỹ hưu của công ty",
               f"Nhân viên tham gia đủ {first} năm thì được hưởng {start}% mức lương bình quân. Sau đó cứ thêm mỗi năm "
               f"được tính thêm {number(step)}%, tối đa {top}%.",
               f"Tham gia quỹ hưu của công ty {_say(r, years)} năm thì được hưởng bao nhiêu phần trăm?",
               f"{first} năm đầu được {start}%, {extra} năm sau được thêm {number(extra * step)}%. "
               f"Tổng cộng là {number(total)}%.")


def tiers(r: random.Random) -> Sum:
    a, b = r.choice([(2, 5), (3, 7), (4, 9), (5, 12)])
    d1 = r.randint(8, 15)
    d2 = d1 + r.randint(5, 12)
    d3 = d2 + r.randint(5, 15)
    years = r.choice([r.randint(1, a - 1), r.randint(a, b - 1), r.randint(b, b + 9)])
    got, why = (d1, f"dưới {a} năm") if years < a else (d2, f"từ đủ {a} năm đến dưới {b} năm") if years < b else (
        d3, f"từ đủ {b} năm trở lên")
    return Sum("Thời gian báo trước khi chuyển bộ phận",
               f"a) {d1} ngày nếu làm việc dưới {a} năm;\nb) {d2} ngày nếu làm việc từ đủ {a} năm đến dưới {b} năm;\n"
               f"c) {d3} ngày nếu làm việc từ đủ {b} năm trở lên.",
               r.choice([f"Tôi làm {_say(r, years)} năm, muốn chuyển bộ phận phải báo trước mấy ngày?",
                         f"Làm {_say(r, years)} năm rồi thì xin chuyển bộ phận cần báo trước bao lâu?"]),
               f"Bạn làm {years} năm, thuộc mức {why}, nên phải báo trước {got} ngày.")


def children(r: random.Random) -> Sum:
    base, more, n = r.choice([4, 6, 8, 9]), r.choice([2, 3, 4]), r.randint(2, 5)
    return Sum("Nghỉ chăm con ngày hè",
               f"Nhân viên có một con nhỏ được nghỉ {base} ngày mỗi mùa hè. Từ con thứ hai trở đi, cứ mỗi con được "
               f"nghỉ thêm {more} ngày.",
               f"Tôi có {_say(r, n)} con nhỏ thì mùa hè được nghỉ chăm con mấy ngày?",
               f"Con đầu được {base} ngày, {n - 1} con sau được thêm {(n - 1) * more} ngày. "
               f"Tổng cộng là {base + (n - 1) * more} ngày.")


def couple(r: random.Random) -> Sum:
    small, big, age = r.choice([6, 8, 9, 11]), r.choice([3, 4, 5, 7]), r.choice([4, 5, 6])
    kid = r.randint(1, 9)
    days = small if kid < age else big
    side = "dưới" if kid < age else "từ đủ"
    return Sum("Nghỉ họp phụ huynh",
               f"Mỗi nhân viên được nghỉ {small} ngày một năm nếu con dưới {age} tuổi, {big} ngày một năm nếu con từ đủ "
               f"{age} tuổi trở lên. Cha và mẹ cùng làm ở công ty thì mỗi người được hưởng riêng.",
               f"Hai vợ chồng tôi cùng làm ở công ty, con {_say(r, kid)} tuổi, cả nhà được nghỉ họp phụ huynh tổng cộng mấy ngày?",
               f"Con {side} {age} tuổi nên mỗi người được {days} ngày. Cả hai vợ chồng được {days * 2} ngày.")


def eligible(r: random.Random) -> Sum:
    need, window = r.choice([(4, 12), (8, 18), (10, 20), (15, 30)])
    have = r.choice([x for x in range(max(1, need - 4), need + 5)])
    kind = r.choice(["gói vay mua nhà", "khám sức khỏe cao cấp", "suất học tiếng Anh"])
    ok = have >= need
    return Sum(f"Điều kiện nhận {kind}",
               f"Nhân viên đóng góp vào quỹ chung từ đủ {need} tháng trở lên trong {window} tháng gần nhất thì được nhận {kind}.",
               f"Trong {_say(r, window)} tháng gần nhất tôi đóng góp quỹ chung {_say(r, have)} tháng thì có được nhận {kind} không?",
               f"Có, bạn đã đóng góp {have} tháng, đủ mức {need} tháng nên được nhận {kind}." if ok else
               f"Không, cần từ đủ {need} tháng mà bạn mới có {have} tháng, còn thiếu {need - have} tháng.")


def cap(r: random.Random) -> Sum:
    pct, pay = r.choice([10, 15, 20, 25, 40]), r.randint(6, 30)
    most = pay * 10 * pct
    ask = max(500, round(most * r.choice([0.6, 0.8, 1.3, 1.6]) / 500) * 500)
    ok = ask <= most
    return Sum("Trừ tiền mua hàng nội bộ",
               f"Mỗi tháng công ty chỉ được trừ tiền mua hàng nội bộ không quá {pct}% tiền lương của nhân viên.",
               f"Lương tôi {_say(r, pay)} triệu, một tháng công ty trừ {money(ask).removesuffix(' đồng')} tiền mua hàng nội bộ có đúng không?",
               f"{pct}% của {pay} triệu là {money(most)}. "
               + (f"Trừ {money(ask)} là đúng vì không vượt mức này." if ok else
                  f"Trừ {money(ask)} là không đúng vì vượt mức này."))


def daily(r: random.Random) -> Sum:
    days, unit, off = r.choice([20, 22, 24, 25]), r.randrange(200, 900, 50), r.randint(2, 7)
    pay = days * unit
    return Sum("Cách tính lương ngày",
               f"1. Lương ngày bằng lương tháng chia cho {days} ngày.\n"
               "2. Ngày nghỉ không báo trước thì không được trả lương của ngày đó.",
               f"Lương tháng {money(pay).removesuffix(' đồng')}, nghỉ không báo trước {_say(r, off)} ngày thì mất bao nhiêu tiền lương?",
               f"Lương ngày là {number(pay / 1000)} triệu chia {days}, bằng {money(unit)}. "
               f"Nghỉ {off} ngày thì mất {money(unit * off)}.")


def trip(r: random.Random) -> Sum:
    meal, room, days = r.choice(range(120, 360, 20)), r.choice(range(300, 900, 50)), r.randint(2, 7)
    return Sum("Công tác phí",
               f"1. Tiền ăn là {meal} nghìn đồng mỗi ngày.\n2. Tiền phòng là {room} nghìn đồng mỗi đêm.\n"
               "3. Vé xe được thanh toán theo hóa đơn.",
               f"Đi công tác {_say(r, days)} ngày {_say(r, days - 1)} đêm thì được tiền ăn và tiền phòng tổng cộng bao nhiêu?",
               f"Tiền ăn là {money(meal * days)}, tiền phòng là {money(room * (days - 1))}. "
               f"Tổng cộng là {money(meal * days + room * (days - 1))}.")


def excess(r: random.Random) -> Sum:
    limit, rate, pay = r.choice([8, 12, 20, 25]), r.choice([0.2, 0.4, 0.6, 0.8]), r.randint(6, 25)
    years = limit + r.randint(1, 6)
    over = years - limit
    return Sum("Thưởng thâm niên vượt mức",
               f"Nhân viên làm việc trên {limit} năm thì ngoài lương còn được thưởng một lần, cứ mỗi năm cao hơn {limit} năm "
               f"được {number(rate)} lần mức lương tháng.",
               f"Tôi làm {_say(r, years)} năm, lương {_say(r, pay)} triệu thì được thưởng thâm niên vượt mức bao nhiêu?",
               f"Bạn vượt {over} năm, mỗi năm được {number(rate)} lần lương, tức {number(rate * pay)} triệu đồng. "
               f"Tổng cộng là {number(over * rate * pay)} triệu đồng.")


def late(r: random.Random) -> Sum:
    pct, debt, days = r.choice([0.1, 0.2, 0.25, 0.5]), r.randint(4, 60), r.choice([5, 8, 10, 12, 15, 20, 30])
    each = debt * 10 * pct
    return Sum("Chậm trả tiền tạm ứng",
               f"Nhân viên chậm trả tiền tạm ứng thì mỗi ngày phải trả thêm {number(pct)}% số tiền chậm trả.",
               f"Tôi chậm trả {_say(r, debt)} triệu tiền tạm ứng trong {_say(r, days)} ngày thì phải trả thêm bao nhiêu?",
               f"Mỗi ngày phải trả thêm {number(pct)}% của {debt} triệu, tức {money(each)}. "
               f"{days} ngày là {money(each * days)}.")


KINDS: tuple[Callable[[random.Random], Sum], ...] = (
    loyalty, share, overtime, stacked, seniority, threshold, tiers, children, couple, eligible, cap, daily, trip, excess,
    late)
