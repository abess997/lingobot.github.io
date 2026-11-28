#!/usr/bin/env python3
"""محاذاة الكابشن مع التعليق الصوتي بدون نموذج تفريغ:
1) نكتشف الوقفات في الصوت (silencedetect)
2) نطابقها مع حدود العبارات (الفواصل) ببرمجة ديناميكية
3) نوزع الكلمات داخل كل عبارة حسب طول النطق
الناتج: timeline.json (عبارات → مجموعات كابشن → كلمات بتوقيت)
"""
import json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).parent
TEMPO = 1.15          # تسريع التعليق (الأصل 52ث بإيقاع سريع)
VO = HERE / "audio" / "vo_raw.mp3"

# كل عبارة = ما بين فاصلتين في النص المنطوق. كل عبارة فيها مجموعات كابشن (سطر يظهر ثم يختفي).
# صيغة الكلمة:  "عرض|منطوق"  ·  *كلمة* = مميزة بصندوق أخضر  ·  @key = مرساة لحدث في الانميشن  ·  ~ = صوت بدون عرض
PHRASES = [
  # S0 — المقدمة
  [["هذي@intro"], ["*أسرع*@fastest", "تسع", "مستودعات"], ["تنمو", "على", "GitHub|قتهب", "الحين"]],
  [["والتسعة", "كلها"], ["*ببلاش*@allfree"]],
  # S1 — T3 Code
  [["T3|تيثري@c1", "Code|كود", "في", "الصدارة"]],
  [["ويخليك", "تتحكم"], ["في", "Claude|كلود@claude", "Code|كود"], ["و Codex|وكودكس@codex", "من", "أي", "كمبيوتر@computer"]],
  [["أو", "حتى", "من", "جوالك@phone"]],
  # S2 — dsh free model
  [["بعدها@c2", "فيه", "Plugin|بلقإن"], ["يعطيك", "DeepSeek|ديبسيك@deepseek", "و Kimi|وكيمي@kimi"], ["*ببلاش*@free2"]],
  [["*بدون*@noapi", "API|أيبيآي", "key|كي"]],
  # S3 — Cloudflare
  [["واللي@c3", "بعده"]],
  [["مهارة", "الفحص", "الأمني"]],
  [["من", "Cloudflare|كلاودفلير"], ["تفحص@scan", "كودك"], ["وتراجع", "كل", "ثغرة@findings", "*مرتين*@twice"]],
  # S4 — Impeccable + Hallmark
  [["بعدين@c4", "Impeccable|إمبيكابل", "و Hallmark|وهولمارك@hallmark"]],
  [["مهارتين@skills", "يخلون", "موقعك"], ["ما", "يبان@redesign", "إنه", "مسوّى"], ["*بالذكاء*@aimade", "*الاصطناعي*"]],
  # S5 — Sherlock
  [["بعدها@c6", "Sherlock|شيرلوك"]],
  [["يطلّع", "لك", "حسابات@socials", "أي", "شخص"], ["في", "كل", "المواقع"], ["من", "*يوزر*@username", "واحد", "بس"]],
  # S6 — OpenMausBot
  [["بعدين@c7", "OpenMausBot|أوبنماوسبوت"]],
  [["بوت", "مفتوح@vm", "المصدر"], ["ياخذ", "كمبيوتر", "خاص", "فيه"], ["يشتغل@work", "عليه"]],
  # S7 — Magpie
  [["و Magpie|وماقباي@c8"]],
  [["تشغّل@menu", "فيه", "Codex|كودكس@m_codex", "على", "DeepSeek|ديبسيك@m_ds"]],
  [["أو", "Claude|كلود@m_claude", "Code|كود", "على", "Kimi|كيمي@m_kimi"]],
  [["من", "شريط", "القوائم"]],
  # S8 — الأغرب
  [["وأغرب@c9", "واحد"], ["هو", "الأخير@last"]],
  [["مشروع", "يحاول@reveal", "يشغّل"], ["GTA|جيتيأي@gtaw", "*6*|سكس@gta"], ["على", "الكمبيوتر@pc"]],
  [["وجاب@count", "*13,000*|ثلاثطعشألف@k13", "نجمة"], ["في", "أقل", "من", "ثلاث@days", "أيام"]],
  # S9
  [["~|ههههه", "بصراحة"]],
  [["أعطيه", "أسبوع"], ["قبل", "ما", "تنتبه", "له", "Rockstar|روكستار@rockstar"]],
  # S10 — CTA
  [["اكتب@end", "*STARS*|ستارز@stars", "بالتعليقات"]],
  [["وأرسل@dm", "لك"], ["روابط@links", "التسعة", "كلها"]],
  # S11
  [["وتأكد@follow", "إنك", "متابعني"]],
  [["لأن", "انستقرام"], ["ما", "يخليني", "أرسل"], ["إلا", "للي", "يتابعوني@followonly"]],
]


def parse(tok):
    key = None
    if "@" in tok:
        tok, key = tok.rsplit("@", 1)
    hl = False
    disp, spoken = (tok.split("|", 1) + [None])[:2]
    if disp.startswith("*") and disp.endswith("*") and len(disp) > 2:
        hl, disp = True, disp[1:-1]
    spoken = spoken or disp
    hidden = disp == "~"
    return {"text": "" if hidden else disp, "spoken": spoken.replace("*", ""), "hl": hl, "key": key, "hidden": hidden}


def pauses():
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(VO), "-af", "silencedetect=noise=-38dB:d=0.12",
                        "-f", "null", "-"], capture_output=True, text=True)
    v = [float(x) for x in re.findall(r"silence_(?:start|end): ([0-9.]+)", r.stderr)]
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(VO)], capture_output=True, text=True).stdout)
    ps = list(zip(v[0::2], v[1::2]))
    end = dur
    if ps and ps[-1][1] >= dur - 0.05:      # آخر صمت = نهاية الكلام
        end = ps[-1][0]; ps = ps[:-1]
    start = 0.0
    if ps and ps[0][0] < 0.05:
        start = ps[0][1]; ps = ps[1:]
    return start, end, ps, dur


def weight(w):
    return len(w["spoken"].replace(" ", "")) + 1.2


def main():
    phrases = [[[parse(t) for t in g] for g in ph] for ph in PHRASES]
    start, end, ps, dur = pauses()
    W = [sum(weight(w) for g in ph for w in g) for ph in phrases]
    tot = sum(W)
    pause_tot = sum(b - a for a, b in ps)
    speech = end - start - pause_tot
    # الحدود المتوقعة (بين العبارات) بالتناسب
    exp, acc = [], 0.0
    for i in range(len(W) - 1):
        acc += W[i]
        exp.append(start + (end - start) * acc / tot)
    import math
    nb, npz = len(exp), len(ps)
    r0 = tot / speech                       # متوسط سرعة النطق (وزن/ثانية)
    SKIP, NOPAUSE = 0.35, 0.12
    # مراسي: (-1, البداية) ... (nb, النهاية). كل حد j إما يطابق وقفة i أو يُستوفى بالتناسب
    T_end = lambda i: start if i == -1 else ps[i][1]
    T_start = lambda i: end if i == npz else ps[i][0]
    def seg_cost(j0, j1, i0, i1):
        w = sum(W[j0 + 1:j1 + 1]); t = T_start(i1) - T_end(i0)
        if t <= 0.05: return 1e9
        inner = sum(b - a for a, b in ps[i0 + 1:i1])   # وقفات داخلية
        r = w / max(0.05, t - inner * 0.5)
        return (j1 - j0) * math.log(r / r0) ** 2 * 4 + NOPAUSE * (j1 - j0 - 1) + SKIP * (i1 - i0 - 1)
    from functools import lru_cache
    sys.setrecursionlimit(10000)
    @lru_cache(None)
    def best(j, i):                      # أقل تكلفة للوصول للمرساة (j,i)
        if j == -1: return (0.0, None) if i == -1 else (1e18, None)
        res = (1e18, None)
        for j0 in range(-1, j):
            for i0 in range(-1, i):
                c0 = best(j0, i0)[0]
                if c0 >= 1e17: continue
                c = c0 + seg_cost(j0, j, i0, i)
                if c < res[0]: res = (c, (j0, i0))
        return res
    match = {}
    node = best(nb, npz)[1]
    while node and node[0] != -1:
        j, i = node; match[j] = ps[i]; node = best(j, i)[1]
    # حدود كل عبارة
    bounds = [(start, None)]
    anchors = {-1: (start, start)}
    anchors.update(match)
    anchors[nb] = (end, end)
    keys = sorted(anchors)
    edges = {}
    for a, b in zip(keys, keys[1:]):
        t0 = anchors[a][1]; t1 = anchors[b][0]
        seg = list(range(a + 1, b + 1))        # العبارات بين المرساتين
        ws = sum(W[s] for s in seg)
        acc = t0
        for s in seg:
            d = (t1 - t0) * W[s] / ws
            edges[s] = (acc, acc + d); acc += d
    out_phr = []
    for s, ph in enumerate(phrases):
        t0, t1 = edges[s]
        ws = sum(weight(w) for g in ph for w in g)
        acc = t0
        groups = []
        for g in ph:
            words = []
            for w in g:
                d = (t1 - t0) * weight(w) / ws
                words.append({**w, "start": round(acc / TEMPO, 3), "end": round((acc + d) / TEMPO, 3)})
                acc += d
            groups.append([w for w in words])
        out_phr.append({"start": round(t0 / TEMPO, 3), "end": round(t1 / TEMPO, 3), "groups": groups})
    keys = {}
    for ph in out_phr:
        for g in ph["groups"]:
            for w in g:
                if w["key"]:
                    keys[w["key"]] = w["start"]
    tl = {"tempo": TEMPO, "duration": round(dur / TEMPO, 3), "speech_end": round(end / TEMPO, 3),
          "phrases": out_phr, "keys": keys,
          "matched_pauses": len(match), "pauses": npz, "boundaries": nb}
    (HERE / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"pauses={npz} boundaries={nb} matched={len(match)} dur={dur/TEMPO:.2f}s")
    for s, ph in enumerate(out_phr):
        txt = " / ".join(" ".join(w["text"] for w in g) for g in ph["groups"])
        m = "●" if s in match else ("◌" if s < nb else " ")
        print(f"{ph['start']:6.2f}-{ph['end']:6.2f} {m} {txt}")


if __name__ == "__main__":
    main()
