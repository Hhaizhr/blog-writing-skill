# -*- coding: utf-8 -*-
"""内容优先的小红书渲染：markdown → 卡片，按实测高度自动缩放/分页。"""
import subprocess, pathlib, re, sys, html as H, tempfile

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
W, Hh = 1080, 1440
PAD = 56
ACC, INK, SUB, MUTE, LINE = "#2563EB", "#14171A", "#3D4650", "#8E959C", "#E9EDF2"

def css(fs, hero=False):
    img_cap = 960 if hero else 440
    return f"""
*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:{W}px;font-family:'PingFang SC','Hiragino Sans GB','Microsoft YaHei',sans-serif;background:#F4F5F7;color:{SUB}}}
.card{{width:{W}px;height:{Hh}px;padding:34px;background:#F4F5F7}}
.inner{{width:100%;height:100%;background:#fff;border-radius:22px;padding:{PAD}px;display:flex;flex-direction:column;box-shadow:0 6px 24px rgba(15,23,42,.06)}}
.head{{display:flex;justify-content:space-between;font-size:24px;color:{MUTE};margin-bottom:34px}}
.kicker{{color:{ACC};font-weight:600}}
.c{{font-size:{fs}px;line-height:1.68;color:{SUB}}}
h2{{font-size:{fs+12}px;line-height:1.38;font-weight:700;color:{INK};margin-bottom:30px}}
p{{margin-bottom:26px}}
strong{{color:{INK};font-weight:700}}
ul{{padding-left:40px;margin:10px 0 26px}}
li{{margin-bottom:16px}}
table{{width:100%;border-collapse:collapse;margin:12px 0 26px;font-size:0.92em}}
td{{border-bottom:1px solid #E6EAF0;padding:13px 8px;text-align:left;vertical-align:top;font-size:0.92em;color:#3D4650}}
th{{color:#14171A;font-weight:600;padding:13px 8px;text-align:left;border-bottom:2px solid #DCE3EC;font-size:0.92em}}
code{{background:#EEF2F7;color:#1D4ED8;padding:2px 12px;border-radius:8px;font-size:0.92em}}
blockquote{{border-left:8px solid {ACC};background:#F1F5F9;padding:22px 26px;border-radius:0 12px 12px 0;margin:22px 0;color:#475569}}
pre{{background:{INK};color:#E2E8F0;padding:26px 30px;border-radius:14px;font-size:{fs-6}px;line-height:1.62;font-family:'SF Mono',Menlo,Consolas,monospace;white-space:pre-wrap;margin:18px 0 26px}}
img{{max-width:100%;max-height:{img_cap}px;width:auto;height:auto;border-radius:14px;margin:12px auto 22px;display:block;border:1px solid {LINE}}}
.foot{{margin-top:auto;display:flex;justify-content:space-between;font-size:22px;color:{MUTE};border-top:2px solid {LINE};padding-top:22px}}
"""

def md2html(md, base=None):
    lines = [l.rstrip() for l in md.strip().split("\n")]
    out, i = [], 0
    while i < len(lines):
        s = lines[i].strip()
        if not s:
            i += 1; continue
        if s.startswith("## "):
            out.append(f"<h2>{H.escape(s[3:])}</h2>"); i += 1; continue
        if s.startswith("> "):
            out.append(f"<blockquote>{inline(s[2:])}</blockquote>"); i += 1; continue
        if s.startswith("```"):
            i += 1; buf = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i]); i += 1
            i += 1
            out.append("<pre>" + H.escape("\n".join(buf)) + "</pre>"); continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(set(c) <= set("-: ") for c in cells):
                    rows.append(cells)
                i += 1
            t = ["<table>"]
            for r, cells in enumerate(rows):
                tag = "th" if r == 0 else "td"
                t.append("<tr>" + "".join(f"<{tag}>{inline(c)}</{tag}>" for c in cells) + "</tr>")
            t.append("</table>")
            out.append("\n".join(t)); continue
        if s.startswith("- "):
            out.append("<ul>")
            while i < len(lines) and lines[i].strip().startswith("- "):
                out.append(f"<li>{inline(lines[i].strip()[2:])}</li>"); i += 1
            out.append("</ul>"); continue
        m = re.match(r"!\[[^\]]*\]\(([^)]+)\)", s)
        if m:
            src = m.group(1)
            if base and not src.startswith(("/", "file:")):
                src = str((pathlib.Path(base) / src).resolve())
            out.append(f'<img src="file://{src}">'); i += 1; continue
        out.append(f"<p>{inline(s)}</p>"); i += 1
    return "\n".join(out)

def inline(t):
    t = H.escape(t)
    t = re.sub(r"`([^`]+)`", r'<code>\1</code>', t)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)

SCRIPT = ('<script>window.addEventListener("load",function(){setTimeout(function(){'
          'document.title="H:"+document.getElementById("c").scrollHeight;},80)});</script>')

def page_html(body, kicker, page, total, fs, valign="", hero=False, foot_left="", foot_right=""):
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css(fs, hero)}</style></head><body>
<div class="card"><div class="inner">
<div class="head"><span class="kicker">{kicker}</span><span>{page:02d}/{total:02d}</span></div>
<div class="c" id="c" style="{valign}">{body}</div>
<div class="foot"><span>{foot_left}</span><span>{foot_right}</span></div>
</div></div>
{SCRIPT}
</body></html>"""

def measure(path):
    path = pathlib.Path(path).resolve()
    r = subprocess.run([CHROME,"--headless=new","--disable-gpu","--no-sandbox","--no-first-run",
        "--allow-file-access-from-files",f"--user-data-dir={tempfile.mkdtemp()}","--virtual-time-budget=4000","--dump-dom",f"file://{path}"],
        capture_output=True, text=True, timeout=60)
    m = re.search(r"<title>H:(\d+)</title>", r.stdout)
    return int(m.group(1)) if m else 0

def shoot(path, out):
    path = pathlib.Path(path).resolve()
    subprocess.run([CHROME,"--headless=new","--disable-gpu","--no-sandbox","--no-first-run",
        "--allow-file-access-from-files","--hide-scrollbars","--force-device-scale-factor=2",
        f"--user-data-dir={tempfile.mkdtemp()}", f"--screenshot={out}", f"--window-size={W},{Hh}",
        f"file://{path}"], capture_output=True, text=True, timeout=60)

def main():
    if len(sys.argv) < 3:
        print("用法: python3 render_xhs.py content.md 输出目录"); sys.exit(1)
    src = pathlib.Path(sys.argv[1]); out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    text = src.read_text()
    fm = dict(re.findall(r"^(\w+):\s*(.+)$", text.split("---")[1], re.M))
    body = text.split("---",2)[2]
    sections = [s.strip() for s in re.split(r"^---\s*$", body, flags=re.M) if s.strip()]
    total = len(sections)+1
    kicker = fm.get("kicker","")
    foot_left = fm.get("footer", "我的博客")
    foot_right = fm.get("footer_right", "")
    # 封面
    cover = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css(40)}
    .cover{{padding:96px 84px}} .k{{font-size:26px;color:{ACC};font-weight:600;letter-spacing:1px}}
    .t{{font-size:96px;line-height:1.38;font-weight:800;color:{INK};margin:auto 0}}
    .s{{font-size:38px;color:{SUB};margin-top:42px}} .rule{{width:120px;height:8px;background:{ACC};margin:46px 0 0}}
    .b{{margin-top:auto}}</style></head><body><div class="card"><div class="inner cover">
    <div class="k">{H.escape(kicker)}</div><div class="b"></div>
    <div class="t">{H.escape(fm.get('title',''))}<br>{H.escape(fm.get('title2',''))}</div>
    <div class="rule"></div><div class="s">{H.escape(fm.get('subtitle',''))}</div>
    </div></div></body></html>"""
    (out/"cover.html").write_text(cover); shoot(out/"cover.html", out/"cover.png")
    print("cover ok")
    for i, sec in enumerate(sections, 2):
        body_html = md2html(sec, src.parent)
        plain = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", sec)
        plain = re.sub(r"^##.*$", "", plain, flags=re.M)
        hero = body_html.count("<img") == 1 and len(re.findall(r"[\u4e00-\u9fff]", plain)) < 40
        fits = None
        for fs in (40,40,38,36,34):
            va = ""
            (out/f"p{i}.html").write_text(page_html(body_html, kicker, i, total, fs, va, hero, foot_left, foot_right))
            h = measure(out/f"p{i}.html")
            if h <= 1060:
                fits = fs
                if h < 760:
                    (out/f"p{i}.html").write_text(page_html(body_html, kicker, i, total, fs, "margin:auto 0", hero, foot_left, foot_right))
                break
        if h > 1060:
            print(f"card {i:02d}: 溢出 h={h}，请把这一段拆成两页（图一页、文字一页）")
        print(f"card {i:02d}: font={fs} h={h}" + (" [整图页]" if hero else ""))
        shoot(out/f"p{i}.html", out/f"card_{i:02d}.png")
main()
