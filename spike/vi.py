"""Luat am tiet tieng Viet + chuan hoa + WER."""
import re, unicodedata as ud
R = set("""a ac ach ai am an ang anh ao ap at au ay ă ăc ăm ăn ăng ăp ăt âc âm ân âng âp ât âu ây e ec em en eng eo ep et ê êch êm ên ênh êp êt êu i ia ich iêc iêm iên iêng iêp iêt iêu im in inh ip it iu o oa oac oach oai oam oan oang oanh oao oap oat oay oăc oăm oăn oăng oăt oc oe oen oeo oet oi om on ong op ot oong ô ôc ôi ôm ôn ông ôp ôt ơ ơi ơm ơn ơp ơt u ua uân uâng uât uây uc uê uêch uênh ui um un ung uơ up ut uy uya uych uyên uyêt uynh uyt uyu uôc uôi uôm uôn uông uôt ư ưa ưc ưi ưng ưt ưu ươc ươi ươm ươn ương ươp ươt ươu y yêm yên yêng yêt yêu""".split())
ON = "ngh ch gh gi kh ng nh ph qu th tr b c d đ g h k l m n p r s t v x".split() + [""]
T = "\u0300\u0301\u0303\u0309\u0323"
def is_vi(w):
    n = ud.normalize("NFD", w.lower()); tone = next((c for c in n if c in T), "")
    b = ud.normalize("NFC", "".join(c for c in n if c not in T))
    for o in ON:
        if not b.startswith(o): continue
        r = b[len(o):]
        if o == "gi" and r in ("", "n", "m", "êng", "ch", "ng", "p", "t"): return True
        front = r[:1] in tuple("eêiy")
        if o in ("k", "gh", "ngh") and not front: continue
        if o in ("c", "ng") and front or o == "g" and r[:1] in ("e", "ê", "y"): continue
        if not (r in R or o == "qu" and "u" + r in R): continue
        if re.search(r"(p|t|c|ch)$", r) and tone not in ("\u0301", "\u0323"): continue
        return True
    return False
def norm(s): return re.findall(r"[^\W_]+", ud.normalize("NFC", s).lower())
def align(a, b):
    n, m = len(a), len(b); d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1): d[i][0] = i
    for j in range(m + 1): d[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(d[i-1][j] + 1, d[i][j-1] + 1, d[i-1][j-1] + (a[i-1] != b[j-1]))
    ops, i, j = [], n, m
    while i or j:
        if i and j and d[i][j] == d[i-1][j-1] + (a[i-1] != b[j-1]): ops.append((a[i-1], b[j-1])); i -= 1; j -= 1
        elif i and d[i][j] == d[i-1][j] + 1: ops.append((a[i-1], None)); i -= 1
        else: ops.append((None, b[j-1])); j -= 1
    return d[n][m], ops[::-1]
def fuse(a, b):
    """Goc la A; doan khac nhau ma B co tu khong phai am tiet Viet thi lay B."""
    out, ca, cb = [], [], []
    def flush():
        out.extend(cb if any(not is_vi(w) for w in cb) else ca); ca.clear(); cb.clear()
    for x, y in align(a, b)[1]:
        if x == y: flush(); out.append(x)
        else:
            if x: ca.append(x)
            if y: cb.append(y)
    flush(); return out
