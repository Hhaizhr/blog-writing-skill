#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中文博客体检：找出“AI 味”的硬伤与结构性毛病。

用法：
    python3 blog_lint.py post.md
    python3 blog_lint.py post.md --json
    python3 blog_lint.py post.md --quiet     # 只打印问题，不打印指标表

只读，不改文件。它查的是模式，不是文笔；命中不等于必须改，不命中也不等于写得好。
"""

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

CJK = re.compile(r"[\u4e00-\u9fff]")

# 一眼 AI 的套话：出现即硬伤（在正文里，不在被引用的原话里）
HARD_PHRASES = [
    "综上所述", "总而言之", "总的来说", "总之，", "值得注意的是", "众所周知",
    "不言而喻", "在当今", "随着", "深入浅出", "希望对你有帮助",
    "希望本文", "让我们一起", "本文将", "本文旨在", "接下来，我们将",
    "最后但同样重要的是", "首先，我们需要", "首先我们", "其次，我们",
    "赋能", "抓手", "底层逻辑", "颗粒度", "组合拳", "闭环思维", "心智模型",
    "一站式", "全方位", "多维度", "助力", "显著提升", "极大提升",
    "不仅是", "更是一种", "既是一种", "在这个时代", "随着技术的不断发展",
]

# 用得多就露馅：单次出现没关系，密度高才成问题
SOFT_PHRASES = [
    "本质上", "换句话说", "简单来说", "需要注意的是", "事实上", "由此可见",
    "也就是说", "这就意味着", "需要注意的是", "与此同时", "不仅仅是",
    "我们可以", "你会", "你会发现", "划重点", "记住这句", "这句话",
]

PATTERNS = [
    ("三连排比", re.compile(r"不仅.{0,24}而且"), "不仅…而且 是最典型的模板句，留一处即可"),
    ("三连排比", re.compile(r"从.{2,10}到.{2,10}，从.{2,10}到.{2,10}"), "排比堆叠，读起来像 PPT"),
    ("二元对照", re.compile(r"不是.{0,20}而是"), "不是A而是B 用两次以上就成了套路"),
    ("八股顺序", re.compile(r"首先[，,].{0,200}?其次"), "首先/其次/最后 是作文腔，技术文用因果和场景推进"),
    ("教科书定义", re.compile(r"所谓.{2,12}[，,]是指"), "先定义再展开，读者容易被劝退"),
    ("空转转折", re.compile(r"然而[，,]"), "转折词不承载信息，删掉句子照样成立"),
    ("元叙述", re.compile(r"本节(将|会)|本篇(将|会)|下面我们"), "作者从正文里跳出来指挥读者，删"),
    ("正确但无用", re.compile(r"具体(情况|场景)具体分析"), "这句话谁都会说，等于没说"),
    ("自我认证", re.compile(r"作为一名.{0,12}(工程师|开发者|程序员)"), "别替读者认证身份"),
    ("空泛量词", re.compile(r"(大量|很多|许多|若干|一些)(的)?(问题|场景|情况|数据)"), "用一个真实数字替换它"),
]

EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def read_blocks(text):
    """返回 (段落列表[(起始行号, 文本)], 代码块行数, 引用行数)。"""
    lines = text.splitlines()
    paras, in_code, code_lines, quote_lines = [], False, 0, 0
    buf, buf_start = [], None

    def flush():
        nonlocal buf, buf_start
        if buf:
            paras.append((buf_start, "".join(buf).strip()))
            buf, buf_start = [], None

    for i, raw in enumerate(lines, 1):
        line = raw.rstrip()
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            flush()
            code_lines += 0
            continue
        if in_code:
            code_lines += 1
            continue
        if not stripped:
            flush()
            continue
        if stripped.startswith(("#", "|", ">", "---", "***")):
            flush()
            if stripped.startswith(">"):
                quote_lines += 1
            continue
        if re.match(r"^([-*+]|\d+[.)])\s+", stripped):
            flush()
            continue
        if buf_start is None:
            buf_start = i
        buf.append(stripped)
    flush()
    return paras, code_lines, quote_lines


def mask_quoted(text):
    """把行内代码和引号里的示例文字抹掉：引用别人的话、列举禁用词不算作者自己的毛病。"""
    def blank(m):
        return " " * len(m.group(0))
    text = re.sub(r"`[^`\n]*`", blank, text)
    text = re.sub(r"「[^」\n]{1,80}」", blank, text)
    text = re.sub(r"“[^”\n]{1,80}”", blank, text)
    text = re.sub(r'"[^"\n]{1,80}"', blank, text)
    return text


def cjk_len(s):
    return len(CJK.findall(s))


def sentences(paras):
    out = []
    for _, p in paras:
        for s in re.split(r"[。！？；!?;]", p):
            s = s.strip()
            if cjk_len(s) >= 4:
                out.append(s)
    return out


def scan_phrases(text, phrases):
    hits = []
    for ph in phrases:
        for m in re.finditer(re.escape(ph), text):
            line = text.count("\n", 0, m.start()) + 1
            hits.append((line, ph))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    path = Path(args.path)
    text = path.read_text(encoding="utf-8")
    total = cjk_len(text)
    paras, code_lines, quote_lines = read_blocks(text)
    sents = sentences(paras)

    scan_text = mask_quoted(text)
    hard = scan_phrases(scan_text, HARD_PHRASES)
    soft = scan_phrases(scan_text, SOFT_PHRASES)
    pats = []
    for name, rx, advice in PATTERNS:
        for m in rx.finditer(scan_text):
            line = text.count("\n", 0, m.start()) + 1
            pats.append((line, name, m.group(0)[:24], advice))

    bold = len(re.findall(r"\*\*[^*]+\*\*", text))
    bold_sentences = [b for b in re.findall(r"\*\*([^*]+)\*\*", text) if cjk_len(b) > 18]
    heads = re.findall(r"^#{1,6}\s+(.+)$", text, re.M)
    noun_heads = [h for h in heads if re.search(r"(实践|思考|总结|探索|研究|之旅|漫谈)$", h.strip())]
    dashes = text.count("——")
    emojis = EMOJI.findall(text)
    numbers = re.findall(r"\d+(?:\.\d+)?\s*(?:ms|s|万|亿|%|QPS|TPS|MB|GB|台|个|倍|条|核|v\d)", text)
    first_person = len(re.findall(r"我(?!们)", text))

    plens = [cjk_len(p) for _, p in paras if cjk_len(p) > 0]
    cv = statistics.pstdev(plens) / statistics.mean(plens) if len(plens) > 1 else 0
    short_paras = sum(1 for n in plens if n < 40)
    long_paras = sum(1 for n in plens if n > 400)
    slens = [cjk_len(s) for s in sents]
    long_sents = sum(1 for n in slens if n > 70)

    # 各节长度是否过于均匀（AI 喜欢每节写差不多长）
    sec_lens, cur = [], 0
    in_code2 = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code2 = not in_code2
            continue
        if in_code2:
            continue
        if re.match(r"^#{1,6}\s", line):
            if cur:
                sec_lens.append(cur)
            cur = 0
            continue
        cur += cjk_len(line)
    if cur:
        sec_lens.append(cur)
    sec_cv = statistics.pstdev(sec_lens) / statistics.mean(sec_lens) if len(sec_lens) > 2 else 1.0

    head_text = "".join(p for _, p in paras)[:300]
    tail_text = "".join(p for _, p in paras)[-220:]

    issues, warns = [], []
    if hard:
        issues.append(("套话", [f"L{l} {p}" for l, p in hard]))
    if pats:
        issues.append(("句式模板", [f"L{l} [{n}] {s}" for l, n, s, _ in pats]))
    if bold and total and bold * 1000 / total > 1.2:
        issues.append(("加粗过密", [f"全文 {bold} 处 / {total} 字，每千字 {bold*1000/total:.1f} 处"]))
    if bold_sentences:
        issues.append(("整句加粗", [f"{len(bold_sentences)} 句被整句加粗，像讲义"]))
    if cv < 0.45 and len(plens) > 8:
        warns.append(f"段落长度太均匀（变异系数 {cv:.2f}），真人写作会忽长忽短")
    if long_paras:
        warns.append(f"{long_paras} 段超过 400 字，中文长文里少见，考虑拆")
    if len(slens) > 20 and long_sents * 100 / len(slens) > 25:
        warns.append(f"{long_sents} 句超过 70 字（占 {long_sents*100/len(slens):.0f}%），读起来喘不过气")
    if sec_cv < 0.3 and len(sec_lens) > 3:
        warns.append(f"各节长度太均匀（变异系数 {sec_cv:.2f}），重点不突出：长节给核心机制，短节给结论")
    if not re.search(r"\d", head_text):
        warns.append("开头 300 字里没有一个数字，缺少具体性")
    if re.search(r"(希望|综上所述|总之|结语)", tail_text):
        warns.append("结尾在复述全文，读者不会因此多记住什么")
    if first_person == 0:
        warns.append("全文没有出现“我”，像个说明书")
    if dashes > 6:
        warns.append(f"破折号 {dashes} 处，超过 6 处就显得刻意")
    if emojis:
        warns.append(f"emoji {len(emojis)} 个")
    if noun_heads:
        warns.append(f"名词化标题 {len(noun_heads)} 个：{noun_heads[:3]}")
    if len(soft) > total / 1200:
        warns.append(f"软套话 {len(soft)} 处（{', '.join(sorted({p for _, p in soft})[:6])}）")
    if numbers and len(numbers) < 3:
        warns.append(f"只有 {len(numbers)} 个带单位的数字，样本感不足")

    if total > 1200:
        img_n = len(re.findall(r"!\[[^\]]*\]\([^)]+\)|<img ", text))
        mermaid_n = len(re.findall(r"```mermaid", text))
        placeholder_n = len(re.findall(r"^>\s*图[:：]", text, re.M))
        if img_n + mermaid_n == 0 and placeholder_n:
            warns.append(f"有 {placeholder_n} 处图还是占位，记得补出来再发")
        elif img_n + mermaid_n == 0:
            warns.append("全文一张图都没有，读起来会漏掉层与层的关系")
        if re.search(r"(时序|顺序执行|调用链)", text) and "sequenceDiagram" not in text and img_n == 0 and not placeholder_n:
            warns.append("讲到了调用顺序，但没有真图；编号列表不算时序图")

    heads_all = re.findall(r"^(#{1,6})\s+(.+)$", text, re.M)
    levels = {len(h) for h, _ in heads_all}
    if len(levels) > 2 or (3 in levels and 2 in levels):
        warns.append(f"标题层级混用：出现了 {sorted(levels)} 级标题，正文统一用二级更清楚")
    if len(re.findall(r"^##\s+\d+[\.、]", text, re.M)) > 1:
        warns.append("小节标题带编号，读起来像论文目录")

    meta = re.findall(r"(读完你会知道|本文分|本篇分|我按.{0,8}重排|按.{0,10}顺序重排|本文结构|下面我们|接下来我们|本文旨在)", text)
    if meta:
        warns.append(f"在交代写作方法（{', '.join(sorted(set(meta)))}），删掉，直接写内容")

    tail_hits = [k for k in ("自测", "参考答案", "下一篇", "欢迎留言", "点个赞", "敬请期待") if k in text]
    if tail_hits:
        warns.append(f"结尾带了不该有的东西：{', '.join(tail_hits)}")
    if "参考文献" not in text and total > 1500:
        warns.append("没有参考文献节：读者没法顺藤摸瓜，你也没法交代哪些是别人的")

    dep = re.findall(r"(书里|书中|原文(?:说|提到)|前面提过|如前所述|上一节说过)", text)
    if len(dep) > 1:
        warns.append(f"依赖外部上下文 {len(dep)} 处（{', '.join(sorted(set(dep)))}），没读过原书的人会断片")

    clean_text = text
    for m in re.finditer(r"```.*?```", text, re.S):
        clean_text = clean_text.replace(m.group(0), "")
    list_lines = len(re.findall(r"^\s*([-*+]|\d+[.)])\s+", clean_text, re.M))
    if total and list_lines > total / 220:
        warns.append(f"列表 {list_lines} 行，占比过高，读者在扫标题而不是读论证")

    score = 100 - 8 * len(set(k for k, _ in issues)) - 3 * len(warns)

    report = {
        "file": str(path),
        "chars_cjk": total,
        "paragraphs": len(plens),
        "para_len_cv": round(cv, 2),
        "section_len_cv": round(sec_cv, 2),
        "sentences": len(slens),
        "avg_sentence": round(sum(slens) / len(slens), 1) if slens else 0,
        "bold": bold,
        "bold_per_1000": round(bold * 1000 / total, 2) if total else 0,
        "code_lines": code_lines,
        "quote_lines": quote_lines,
        "headings": len(heads),
        "first_person": first_person,
        "numbers": len(numbers),
        "score": max(0, min(100, score)),
        "hard_hits": [f"L{l} {p}" for l, p in hard],
        "pattern_hits": [f"L{l} [{n}] {s}" for l, n, s, _ in pats],
        "warnings": warns,
    }

    if total < 50:
        print(f"## {path.name}\n- 只有 {total} 个汉字，太短，不评分。")
        return

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    if not args.quiet:
        print(f"## {path.name}")
        print(f"- 字数（汉字）：{total}")
        print(f"- 段落 {len(plens)}，句 {len(slens)}，均句长 {report['avg_sentence']} 字，段长变异系数 {cv:.2f}")
        print(f"- 加粗 {bold} 处（每千字 {report['bold_per_1000']}），小标题 {len(heads)}，代码 {code_lines} 行")
        print(f"- 第一人称 {first_person} 次，带单位数字 {len(numbers)} 个，评分 {report['score']}/100")
        print()

    if issues or warns:
        print("## 需要处理")
        for kind, items in issues:
            print(f"\n### {kind}")
            for it in items[:12]:
                print(f"- {it}")
        if warns:
            print("\n### 建议")
            for w in warns:
                print(f"- {w}")
    else:
        print("没查出结构性问题。剩下的靠人读一遍。")

    if issues:
        sys.exit(1)


if __name__ == "__main__":
    main()
