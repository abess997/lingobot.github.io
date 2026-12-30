#!/usr/bin/env python3
"""مكتبة الخطوط العربية لمحرر الفيديو.

    python3 tools/fonts.py list                       كل الخطوط وأوزانها ورخصها
    python3 tools/fonts.py import fonts.rar           استيراد أرشيف (rar/zip) أو مجلد
    python3 tools/fonts.py preview [--text "..."]     لوحة معاينة لكل الخطوط (تُرندر بـ ffmpeg/libass)

fonts/open/   خطوط برخصة OFL/Apache — مرفوعة لـ git
fonts/local/  بقية الخطوط — لا تُرفع (المستودع عام ورخصها لا تسمح بإعادة النشر)، تُستورد في كل جلسة
الاستيراد يحتاج: pip install fonttools (ولملفات rar: apt-get install unrar)
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "fonts"
INDEX = FONTS / "fonts.json"
EXTS = {".ttf", ".otf", ".ttc"}
# نسبة ارتفاع الألف إلى حجم السطر في DejaVu Sans Bold: المرجع الذي ضُبطت عليه أحجام الـ presets
REF_ALEF = 0.6527


def load():
    return json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() else {}


def available(slug):
    fam = load().get(slug)
    return bool(fam) and all((FONTS / fam["store"] / slug / f["file"]).exists() for f in fam["faces"])


def find_face(slug, weight=None):
    """يرجع (بيانات العائلة، بيانات الوزن، مجلد الخط). الوزن الافتراضي: الأقرب إلى 700."""
    idx = load()
    if slug not in idx:
        sys.exit(f"خط غير موجود: {slug}. شغّل: python3 tools/fonts.py list")
    fam = idx[slug]
    want = weight or 700
    face = min(fam["faces"], key=lambda f: (f["italic"], abs(f["weight"] - want), -f["weight"]))
    folder = FONTS / fam["store"] / slug
    if not (folder / face["file"]).exists():
        sys.exit(f"ملف الخط «{slug}» غير موجود في هذه الجلسة (رخصته لا تسمح برفعه لـ GitHub).\n"
                 "ارفع أرشيف الخطوط ثم شغّل: python3 tools/fonts.py import <الأرشيف>")
    return fam, face, folder


def extract(src, dest):
    env = {**os.environ, "LC_ALL": "C.UTF-8"}  # بدونها يفشل unrar مع الأسماء العربية
    if src.suffix.lower() == ".zip":
        shutil.unpack_archive(src, dest)
    elif shutil.which("unrar"):
        subprocess.run(["unrar", "x", "-inul", "-o+", str(src), f"{dest}/"], check=True, env=env)
    else:
        sys.exit("فك rar يحتاج: apt-get install -y unrar")


def alef_scale(f):
    """معامل يوحّد الحجم الظاهري: libass يقيس الحجم بـ winAscent+winDescent وهو يختلف كثيراً بين الخطوط."""
    from fontTools.pens.boundsPen import BoundsPen
    gs = f.getGlyphSet()
    pen = BoundsPen(gs)
    gs[f.getBestCmap()[0x627]].draw(pen)
    o = f["OS/2"]
    line = o.usWinAscent + o.usWinDescent
    if not pen.bounds or not line:
        return 1.0
    return round(min(2.0, max(0.6, REF_ALEF / (pen.bounds[3] / line))), 2)


def cmd_import(a):
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        sys.exit("يحتاج: pip install fonttools")
    src = Path(a.source)
    if not src.exists():
        sys.exit(f"غير موجود: {src}")
    idx = load()
    with tempfile.TemporaryDirectory() as tmp:
        base = src
        if src.is_file():
            base = Path(tmp)
            extract(src, base)
        groups = {}
        for p in sorted(base.rglob("*")):
            if p.suffix.lower() in EXTS and p.is_file():
                groups.setdefault(p.parent, []).append(p)
        for folder, files in groups.items():
            title = re.sub(r"^\d+\s*-\s*", "", folder.name).strip()
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            if not slug:
                print(f"✗ تجاهل مجلد بلا اسم لاتيني: {folder.name}")
                continue
            faces, lic = [], ""
            for p in files:
                try:
                    f = TTFont(p, fontNumber=0)
                    if "fvar" in f:  # النسخ المتغيرة مكررة، و libass لا يختار أوزانها
                        continue
                    n, cmap = f["name"], f.getBestCmap() or {}
                    if 0x627 not in cmap:
                        print(f"✗ لا يدعم العربي: {p.name}")
                        continue
                    ps = n.getDebugName(6) or p.stem
                    lic += f"{n.getDebugName(13) or ''} {n.getDebugName(14) or ''}"
                    faces.append((p, {
                        "file": re.sub(r"[^\w.-]", "", ps) + p.suffix.lower(),
                        # libass يطابق خطوط CFF باسم PostScript و TrueType بالاسم الكامل (الامتداد لا يكفي)
                        "ass_name": (ps if "CFF " in f else n.getDebugName(4)).strip(),
                        "weight": f["OS/2"].usWeightClass,
                        "italic": "italic" in (p.stem + ps).lower(),
                        "size_scale": alef_scale(f), "latin": 0x41 in cmap}))
                except Exception as e:  # ملف تالف لا يوقف بقية الاستيراد
                    print(f"✗ {p.name}: {e}")
            if not faces:
                continue
            kind = ("OFL-1.1" if "Open Font License" in lic else
                    "Apache-2.0" if "Apache License" in lic else "restricted")
            store = "local" if kind == "restricted" else "open"
            dest = FONTS / store / slug
            dest.mkdir(parents=True, exist_ok=True)
            for p, meta in faces:
                shutil.copyfile(p, dest / meta["file"])
            for t in folder.glob("OFL*.txt"):
                shutil.copyfile(t, dest / t.name)
            idx[slug] = {**idx.get(slug, {}), "title": title, "store": store, "license": kind,
                         "note": idx.get(slug, {}).get("note", ""),
                         "faces": sorted((m for _, m in faces), key=lambda m: (m["italic"], m["weight"], m["file"]))}
    if not groups:
        sys.exit("لا توجد خطوط في المصدر")
    INDEX.write_text(json.dumps(dict(sorted(idx.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"✓ {len(groups)} مجلد خطوط. المكتبة الآن {len(idx)} عائلة.")


def cmd_list(_):
    for slug, f in load().items():
        ready = available(slug)
        weights = ",".join(map(str, sorted({x["weight"] for x in f["faces"]})))
        print(f"{'✓' if ready else '○'} {slug:26} {weights:36} {f['license']:11} {f['note']}")
    print("\n✓ جاهز   ○ يحتاج استيراد الأرشيف في هذه الجلسة")


def cmd_preview(a):
    cells = [s for s, f in load().items() if (FONTS / f["store"] / s).exists()]
    if not cells:
        sys.exit("لا توجد خطوط")
    W, H, cols = 640, 230, 4
    with tempfile.TemporaryDirectory() as tmp:
        for i, slug in enumerate(cells):
            _, face, folder = find_face(slug)
            size = round(54 * face["size_scale"])
            ass = Path(tmp) / f"{i}.ass"
            ass.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: T,{face['ass_name']},{size},&H00FFFFFF,&H00000000,0,1,3,0,5,10,10,0
Style: L,DejaVu Sans,20,&H001AE1FF,&H00000000,0,1,0,0,2,10,10,8

[Events]
Format: Layer, Start, End, Style, Text
Dialogue: 0,0:00:00.00,0:00:05.00,T,{{\\pos({W // 2},{H // 2 - 14})}}{a.text}
Dialogue: 0,0:00:00.00,0:00:05.00,L,{slug} · {face['weight']}
""", encoding="utf-8")
            r = subprocess.run(["ffmpeg", "-y", "-v", "verbose", "-f", "lavfi", "-i", f"color=0x20242c:s={W}x{H}:d=1",
                                "-vf", f"ass={ass}:fontsdir={folder}", "-frames:v", "1", f"{tmp}/{i:03d}.png"],
                               capture_output=True, text=True)
            if r.returncode:
                sys.exit(r.stderr[-800:])
            picked = [ln for ln in r.stderr.splitlines() if "fontselect: (" + face["ass_name"] in ln]
            if not picked or Path(face["file"]).stem.lower() not in picked[0].split("->")[1].replace(" ", "").lower():
                print(f"⚠ {slug}: طُلب {face['ass_name']} واختار libass: {picked}")
        rows = -(-len(cells) // cols)
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", f"{tmp}/%03d.png", "-vf",
                        f"tile={cols}x{rows}:padding=4", "-frames:v", "1", str(out)], check=True)
    print(f"✓ {out} ({len(cells)} خط)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    i = sub.add_parser("import")
    i.add_argument("source")
    i.set_defaults(fn=cmd_import)
    v = sub.add_parser("preview")
    v.add_argument("--text", default="تعلّم صناعة المحتوى ٢٠٢٦")
    v.add_argument("--out", default=str(FONTS / "preview.png"))
    v.set_defaults(fn=cmd_preview)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
