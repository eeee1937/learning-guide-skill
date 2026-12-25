#!/usr/bin/env python3
"""md2pdf.py —— 把《学习攻略指南》Markdown 转成排版良好的 PDF（零第三方依赖）。

原理：内置 Markdown 解析器生成带中文排版样式的 HTML，再调用本机 Chromium 内核浏览器
（Microsoft Edge / Google Chrome / Chromium）的无头模式打印为 PDF。

用法：
  python md2pdf.py 攻略.md [-o 输出.pdf] [--title 标题] [--subtitle 副标题]
                   [--no-cover] [--no-toc] [--page-break] [--offline]
                   [--keep-html] [--browser 浏览器路径] [--wait 毫秒]

支持：标题、段落、粗体/斜体/删除线、行内代码、链接、图片、有序/无序/任务列表（可嵌套）、
表格（含对齐）、引用与 GitHub 风格提示框（> [!NOTE] 等）、代码块、分隔线、
Mermaid 图（联网时渲染为图，离线时以源码显示）、LaTeX 公式（联网时用 KaTeX 渲染）。
自动生成封面、可点击目录和页码。

依赖：Python 3.8+；任一 Chromium 内核浏览器（可用 --browser 或环境变量 MD2PDF_BROWSER 指定）。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# 行内解析
# ---------------------------------------------------------------------------

CJK = "[\u2e80-\u9fff\u3000-\u303f\uff00-\uffef]"
HOLD_RE = re.compile("\x00(\\d+)\x00")


class Inline:
    """把一段行内 Markdown 渲染为 HTML。用占位符保护代码、公式、链接，避免被二次处理。"""

    def __init__(self, base_dir: Path):
        self.store: list[str] = []
        self.base_dir = base_dir
        self.has_math = False

    def _hold(self, s: str) -> str:
        self.store.append(s)
        return f"\x00{len(self.store) - 1}\x00"

    def _resolve_src(self, src: str) -> str:
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", src) or src.startswith("#"):
            return src
        p = (self.base_dir / src).resolve()
        return p.as_uri() if p.exists() else src

    def _fmt(self, t: str) -> str:
        t = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", t)
        t = re.sub(r"(?<![\w])__(?=\S)(.+?)(?<=\S)__(?![\w])", r"<strong>\1</strong>", t)
        t = re.sub(r"(?<![*\w])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![*\w])", r"<em>\1</em>", t)
        t = re.sub(r"~~(?=\S)(.+?)(?<=\S)~~", r"<del>\1</del>", t)
        return t

    def render(self, text: str) -> str:
        # 1. 代码片段
        def code(m: re.Match) -> str:
            body = m.group(2)
            if len(body) > 1 and body.startswith(" ") and body.endswith(" "):
                body = body[1:-1]
            return self._hold("<code>" + html.escape(body) + "</code>")

        text = re.sub(r"(?<!\\)(`+)(.+?)(?<!`)\1(?!`)", code, text, flags=re.S)

        # 2. 公式（必须在转义字符处理前保护，否则 LaTeX 矩阵换行 \\ 和范数 \| 会被吞掉）
        def math(m: re.Match) -> str:
            self.has_math = True
            return self._hold(html.escape(m.group(0)))

        text = re.sub(r"\$\$(.+?)\$\$", math, text, flags=re.S)
        text = re.sub(r"\\\[(.+?)\\\]", math, text, flags=re.S)
        text = re.sub(r"\\\((.+?)\\\)", math, text, flags=re.S)
        text = re.sub(r"(?<![\w$\\])\$(?=[^\s$])([^$\n]+?)(?<=[^\s$\\])\$(?![\w$])", math, text)

        # 3. 转义字符
        text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|$~<>])",
                      lambda m: self._hold(html.escape(m.group(1))), text)

        # 4. HTML 转义（保留 <br>）
        text = html.escape(text, quote=False)
        text = re.sub(r"&lt;br\s*/?&gt;", "<br>", text)

        # 5. 图片与链接
        def img(m: re.Match) -> str:
            alt, src = m.group(1), m.group(2)
            src = self._resolve_src(html.unescape(src))
            return self._hold(f'<img src="{html.escape(src)}" alt="{alt}">')

        text = re.sub(r'!\[([^\]]*)\]\((\S+?)(?:\s+"[^"]*")?\)', img, text)

        def link(m: re.Match) -> str:
            label, href = m.group(1), html.unescape(m.group(2))
            if not href.startswith("#"):
                href = self._resolve_src(href)
            return self._hold(f'<a href="{html.escape(href)}">{self._fmt(label)}</a>')

        text = re.sub(r'\[([^\]]+)\]\((\S+?)(?:\s+"[^"]*")?\)', link, text)

        def autolink(m: re.Match) -> str:
            url = m.group(0)
            trail = ""
            while url and url[-1] in ".,;:!?":
                trail = url[-1] + trail
                url = url[:-1]
            return self._hold(f'<a href="{url}">{url}</a>') + trail

        text = re.sub(r"https?://[^\s<>\"'()（）【】，。；：！？、]+", autolink, text)

        # 6. 强调
        text = self._fmt(text)

        # 7. 还原占位符（可能嵌套）
        for _ in range(10):
            new = HOLD_RE.sub(lambda m: self.store[int(m.group(1))], text)
            if new == text:
                break
            text = new
        return text


# ---------------------------------------------------------------------------
# 块级解析
# ---------------------------------------------------------------------------

FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([^\s`]*)")
HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
HR_RE = re.compile(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$")
QUOTE_RE = re.compile(r"^\s{0,3}>")
LIST_RE = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
ALERT_RE = re.compile(r"^\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$", re.I)
ALERT_TITLES = {"NOTE": "说明", "TIP": "提示", "IMPORTANT": "重要", "WARNING": "警告", "CAUTION": "注意"}


class Renderer:
    def __init__(self, base_dir: Path, skip_first_h1: bool):
        self.base_dir = base_dir
        self.toc: list[tuple[int, str, str]] = []
        self.title: str | None = None
        self.skip_first_h1 = skip_first_h1
        self.sec = 0
        self.has_math = False
        self.has_mermaid = False

    # -- helpers ----------------------------------------------------------
    def inline(self, text: str) -> str:
        r = Inline(self.base_dir)
        out = r.render(text)
        self.has_math |= r.has_math
        return out

    @staticmethod
    def is_table_start(lines: list[str], i: int) -> bool:
        return "|" in lines[i] and i + 1 < len(lines) and bool(TABLE_SEP_RE.match(lines[i + 1])) \
            and "-" in lines[i + 1]

    def is_block_start(self, lines: list[str], i: int) -> bool:
        line = lines[i]
        return bool(FENCE_RE.match(line) or HEADING_RE.match(line) or HR_RE.match(line)
                    or QUOTE_RE.match(line) or LIST_RE.match(line) or self.is_table_start(lines, i))

    @staticmethod
    def split_row(line: str) -> list[str]:
        s = line.strip()
        if s.startswith("|"):
            s = s[1:]
        if s.endswith("|") and not s.endswith("\\|"):
            s = s[:-1]
        cells, cur, in_code, i = [], "", False, 0
        while i < len(s):
            c = s[i]
            if c == "\\" and i + 1 < len(s) and s[i + 1] == "|":
                cur += "|" if in_code else "\\|"
                i += 2
                continue
            if c == "`":
                in_code = not in_code
            if c == "|" and not in_code:
                cells.append(cur.strip())
                cur = ""
            else:
                cur += c
            i += 1
        cells.append(cur.strip())
        return cells

    # -- main -------------------------------------------------------------
    def render(self, lines: list[str]) -> str:
        out: list[str] = []
        i, n = 0, len(lines)
        while i < n:
            line = lines[i]
            if not line.strip():
                i += 1
                continue

            # 代码块
            m = FENCE_RE.match(line)
            if m:
                indent, fence, lang = len(m.group(1)), m.group(2), m.group(3).lower()
                body = []
                i += 1
                while i < n:
                    s = lines[i].strip()
                    if s and set(s) == {fence[0]} and len(s) >= len(fence):
                        i += 1
                        break
                    raw = lines[i]
                    strip = min(indent, len(raw) - len(raw.lstrip(" ")))
                    body.append(raw[strip:])
                    i += 1
                code = html.escape("\n".join(body))
                if lang == "mermaid":
                    self.has_mermaid = True
                    out.append(f'<pre class="mermaid">{code}</pre>')
                else:
                    label = f'<span class="lang">{html.escape(lang)}</span>' if lang else ""
                    out.append(f'<pre class="code">{label}<code>{code}</code></pre>')
                continue

            # 标题
            m = HEADING_RE.match(line)
            if m:
                level, text = len(m.group(1)), m.group(2)
                i += 1
                inner = self.inline(text)
                if level == 1 and self.title is None:
                    self.title = re.sub(r"<[^>]+>", "", inner)
                    if self.skip_first_h1:
                        continue
                self.sec += 1
                hid = f"sec-{self.sec}"
                if level in (2, 3):
                    self.toc.append((level, hid, inner))
                out.append(f'<h{level} id="{hid}">{inner}</h{level}>')
                continue

            # 分隔线
            if HR_RE.match(line):
                out.append("<hr>")
                i += 1
                continue

            # 表格
            if self.is_table_start(lines, i):
                header = self.split_row(line)
                aligns = []
                for cell in self.split_row(lines[i + 1]):
                    c = cell.strip()
                    aligns.append("center" if c.startswith(":") and c.endswith(":")
                                  else "right" if c.endswith(":") else "")
                i += 2
                rows = []
                while i < n and lines[i].strip() and "|" in lines[i]:
                    rows.append(self.split_row(lines[i]))
                    i += 1

                def cell_html(tag: str, j: int, txt: str) -> str:
                    a = aligns[j] if j < len(aligns) else ""
                    style = f' style="text-align:{a}"' if a else ""
                    return f"<{tag}{style}>{self.inline(txt)}</{tag}>"

                ths = "".join(cell_html("th", j, c) for j, c in enumerate(header))
                trs = []
                for r in rows:
                    r = (r + [""] * len(header))[: max(len(header), 1)]
                    trs.append("<tr>" + "".join(cell_html("td", j, c) for j, c in enumerate(r)) + "</tr>")
                out.append(f'<table><thead><tr>{ths}</tr></thead><tbody>{"".join(trs)}</tbody></table>')
                continue

            # 引用 / 提示框
            if QUOTE_RE.match(line):
                body = []
                while i < n and QUOTE_RE.match(lines[i]):
                    body.append(re.sub(r"^\s{0,3}> ?", "", lines[i]))
                    i += 1
                am = ALERT_RE.match(body[0]) if body else None
                if am:
                    kind = am.group(1).upper()
                    inner = self.render(body[1:])
                    out.append(f'<div class="alert alert-{kind.lower()}"><div class="alert-title">'
                               f'{ALERT_TITLES[kind]}</div>{inner}</div>')
                else:
                    out.append(f"<blockquote>{self.render(body)}</blockquote>")
                continue

            # 列表
            if LIST_RE.match(line):
                html_list, i = self.render_list(lines, i)
                out.append(html_list)
                continue

            # 段落
            para = []
            while i < n and lines[i].strip():
                if para and self.is_block_start(lines, i):
                    break
                para.append(lines[i])
                i += 1
            out.append(f"<p>{self.render_para(para)}</p>")
        return "\n".join(out)

    def render_para(self, para: list[str]) -> str:
        text = ""
        for k, raw in enumerate(para):
            hard = raw.endswith("  ") or raw.rstrip().endswith("\\") and not raw.rstrip().endswith("\\\\")
            s = raw.strip()
            if hard and s.endswith("\\"):
                s = s[:-1]
            if k == 0:
                text = s
            elif re.search(CJK + "$", text) and re.match(CJK, s):
                text += s
            else:
                text += "\n" + s
            if hard and k < len(para) - 1:
                text += "\x01"
        return self.inline(text).replace("\x01", "<br>")

    def render_list(self, lines: list[str], i: int) -> tuple[str, int]:
        n = len(lines)
        m = LIST_RE.match(lines[i])
        base = len(m.group(1))
        ordered = m.group(2)[0].isdigit()
        start = int(re.match(r"\d+", m.group(2)).group()) if ordered else 1
        items: list[tuple[list[str], bool]] = []
        loose = False
        while i < n:
            m = LIST_RE.match(lines[i])
            if not m or len(m.group(1)) > base + 1 or m.group(2)[0].isdigit() != ordered \
                    or len(m.group(1)) < base:
                break
            content_indent = len(m.group(1)) + len(m.group(2)) + 1
            item = [m.group(3)]
            i += 1
            had_blank = False
            while i < n:
                l = lines[i]
                if not l.strip():
                    j = i
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n and len(lines[j]) - len(lines[j].lstrip(" ")) > base:
                        item.extend([""] * (j - i))
                        had_blank = True
                        i = j
                        continue
                    break
                ind = len(l) - len(l.lstrip(" "))
                if ind > base:
                    item.append(l[min(ind, content_indent):])
                    i += 1
                    continue
                # 懒惰续行：紧跟在段落文字后的非块级行
                if item[-1].strip() and not self.is_block_start(lines, i):
                    item.append(l.strip())
                    i += 1
                    continue
                break
            if had_blank:
                loose = True
            items.append((item, had_blank))
            # 列表项之间的空行
            if i < n and not lines[i].strip():
                j = i
                while j < n and not lines[j].strip():
                    j += 1
                nm = LIST_RE.match(lines[j]) if j < n else None
                if nm and base <= len(nm.group(1)) <= base + 1 and nm.group(2)[0].isdigit() == ordered:
                    loose = True
                    i = j
                    continue
                break

        lis = []
        for item, _ in items:
            first = item[0]
            check = ""
            tm = re.match(r"^\[([ xX])\]\s+", first)
            if tm:
                check = '<span class="task">' + ("☑" if tm.group(1).lower() == "x" else "☐") + "</span> "
                item = [first[tm.end():]] + item[1:]
            body = self.render(item)
            if not loose and body.startswith("<p>"):
                end = body.find("</p>")
                body = body[3:end] + body[end + 4:]
            cls = ' class="task-item"' if check else ""
            lis.append(f"<li{cls}>{check}{body}</li>")
        tag = "ol" if ordered else "ul"
        start_attr = f' start="{start}"' if ordered and start != 1 else ""
        return f"<{tag}{start_attr}>{''.join(lis)}</{tag}>", i


# ---------------------------------------------------------------------------
# HTML 模板
# ---------------------------------------------------------------------------

CSS = r"""
@page { size: A4; margin: 18mm 16mm 18mm 16mm;
  @bottom-center { content: counter(page) " / " counter(pages); font-size: 8.5pt; color: #8a94a6; } }
@page cover { margin: 0; @bottom-center { content: none; } }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: "Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC",
  "Source Han Sans SC", "WenQuanYi Micro Hei", "Segoe UI", sans-serif;
  font-size: 10.5pt; line-height: 1.75; color: #1f2933; margin: 0; }
.cover { page: cover; break-after: page; height: 297mm; padding: 0 22mm; display: flex;
  flex-direction: column; justify-content: center;
  background: linear-gradient(160deg, #0f3b73 0%, #1a5fb4 55%, #3d8bd9 100%); color: #fff; }
.cover .tag { font-size: 11pt; letter-spacing: 4px; opacity: .85; margin-bottom: 14mm; }
.cover h1.cover-title { font-size: 30pt; line-height: 1.35; margin: 0 0 8mm; border: none; color: #fff; text-wrap: balance; }
.cover .subtitle { font-size: 13pt; opacity: .92; margin-bottom: 30mm; }
.cover .meta { font-size: 10pt; opacity: .8; border-top: 1px solid rgba(255,255,255,.4); padding-top: 5mm; }
.toc { break-after: page; }
.toc h2 { margin-top: 0; }
.toc ul { list-style: none; padding-left: 0; margin: 0; }
.toc li { padding: 1.2mm 0; border-bottom: 1px dotted #d5dbe5; }
.toc li.l3 { padding-left: 7mm; font-size: 9.5pt; color: #52606d; border-bottom: none; }
.toc a { color: inherit; text-decoration: none; }
h1, h2, h3, h4, h5, h6 { line-height: 1.4; break-after: avoid; page-break-after: avoid; color: #0f3b73; }
h1 { font-size: 20pt; border-bottom: 3px solid #1a5fb4; padding-bottom: 2mm; }
h2 { font-size: 15.5pt; margin: 9mm 0 3mm; padding: 1.5mm 0 1.5mm 3.5mm; border-left: 5px solid #1a5fb4;
  background: #f1f6fd; }
body.page-break h2 { break-before: page; }
body.page-break .toc + h2, body.page-break h2:first-of-type { break-before: auto; }
h3 { font-size: 12.5pt; margin: 6mm 0 2mm; color: #1a5fb4; }
h4 { font-size: 11pt; margin: 4mm 0 1.5mm; }
p { margin: 1.8mm 0; orphans: 3; widows: 3; text-align: justify; }
a { color: #1a5fb4; text-decoration: none; word-break: break-all; }
strong { color: #102a43; }
code { font-family: "Cascadia Mono", Consolas, "JetBrains Mono", Menlo, monospace; font-size: .88em;
  background: #eef1f5; padding: .1em .35em; border-radius: 3px; }
pre { position: relative; background: #f6f8fa; border: 1px solid #dde3ea; border-radius: 5px;
  padding: 3mm 3.5mm; margin: 3mm 0; font-size: 8.6pt; line-height: 1.55; white-space: pre-wrap;
  word-break: break-all; overflow-wrap: anywhere; }
pre code { background: none; padding: 0; font-size: 1em; }
pre .lang { position: absolute; top: 1mm; right: 2.5mm; font-size: 7pt; color: #8a94a6;
  text-transform: uppercase; font-family: sans-serif; }
pre.mermaid { background: #fff; text-align: center; break-inside: avoid; font-family: inherit; }
pre.mermaid:not([data-processed])::before { content: "流程图（Mermaid 源码，联网导出可渲染为图）";
  display: block; text-align: left; color: #8a94a6; font-size: 7.5pt; margin-bottom: 1mm; }
pre.mermaid:not([data-processed]) { text-align: left; background: #fbfcfe; }
pre.mermaid svg { max-width: 100%; height: auto; }
table { width: 100%; border-collapse: collapse; margin: 3mm 0; font-size: 8.8pt; line-height: 1.5; }
thead { display: table-header-group; }
tr { break-inside: avoid; page-break-inside: avoid; }
th { background: #e3edf9; color: #0f3b73; font-weight: 600; }
th, td { border: 1px solid #cdd6e2; padding: 1.4mm 2mm; vertical-align: top; text-align: left;
  overflow-wrap: anywhere; }
tbody tr:nth-child(even) td { background: #f8fafc; }
blockquote { margin: 3mm 0; padding: 1.5mm 4mm; border-left: 4px solid #c3d3e8; background: #f6f9fd;
  color: #3e4c59; }
blockquote p { margin: 1mm 0; }
.alert { margin: 3mm 0; padding: 2mm 4mm; border-left: 4px solid; border-radius: 3px; break-inside: avoid; }
.alert-title { font-weight: 700; margin-bottom: .5mm; }
.alert-note { border-color: #1a5fb4; background: #eef5fd; } .alert-note .alert-title { color: #1a5fb4; }
.alert-tip { border-color: #1f883d; background: #edf8f0; } .alert-tip .alert-title { color: #1f883d; }
.alert-important { border-color: #8250df; background: #f5f0fd; } .alert-important .alert-title { color: #8250df; }
.alert-warning { border-color: #bf8700; background: #fdf8e8; } .alert-warning .alert-title { color: #9a6700; }
.alert-caution { border-color: #cf222e; background: #fdf0f0; } .alert-caution .alert-title { color: #cf222e; }
ul, ol { margin: 1.5mm 0; padding-left: 6mm; }
li { margin: .8mm 0; }
li > p { margin: .8mm 0; }
li.task-item { list-style: none; margin-left: -5mm; }
.task { font-size: 1.05em; color: #1a5fb4; }
hr { border: none; border-top: 1px solid #d5dbe5; margin: 5mm 0; }
img { max-width: 100%; }
.katex-display { margin: 2.5mm 0; font-size: 0.94em; overflow-x: hidden; }
"""

MERMAID_JS = """<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
<script>if (window.mermaid) { mermaid.initialize({startOnLoad: true, theme: 'neutral',
  flowchart: {useMaxWidth: true, htmlLabels: true}}); }</script>"""

KATEX_JS = """<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16/dist/katex.min.css">
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16/dist/katex.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16/dist/contrib/auto-render.min.js"></script>
<script>document.addEventListener("DOMContentLoaded", function () {
  if (window.renderMathInElement) {
    renderMathInElement(document.body, {
      delimiters: [{left: "$$", right: "$$", display: true},
                   {left: "\\\\(", right: "\\\\)", display: false},
                   {left: "$", right: "$", display: false}],
      throwOnError: false,
      ignoredTags: ["script", "noscript", "style", "textarea", "pre", "code"]
    });
  }
});</script>"""


def build_html(md_text: str, base_dir: Path, args: argparse.Namespace) -> tuple[str, str]:
    md_text = md_text.replace("\r\n", "\n").replace("\r", "\n").expandtabs(4)
    if md_text.startswith("\ufeff"):
        md_text = md_text[1:]
    # 去掉 YAML front matter
    fm = re.match(r"^---\n.*?\n---\n", md_text, flags=re.S)
    if fm:
        md_text = md_text[fm.end():]

    r = Renderer(base_dir, skip_first_h1=not args.no_cover)
    body = r.render(md_text.split("\n"))
    title = args.title or r.title or "学习攻略指南"

    parts = []
    if not args.no_cover:
        sub = f'<div class="subtitle">{html.escape(args.subtitle)}</div>' if args.subtitle else \
            '<div class="subtitle">知识体系 · 学习资源 · 技术路线 · 新手补充讲解</div>'
        today = _dt.date.today().isoformat()
        parts.append(f'<section class="cover"><div class="tag">LEARNING GUIDE · 学习攻略指南</div>'
                     f'<h1 class="cover-title">{html.escape(title)}</h1>{sub}'
                     f'<div class="meta">生成日期：{today}</div></section>')
    if not args.no_toc and r.toc:
        items = "".join(
            f'<li class="l{lvl}"><a href="#{hid}">{re.sub(r"<a [^>]*>|</a>", "", text)}</a></li>'
            for lvl, hid, text in r.toc)
        parts.append(f'<nav class="toc"><h2>目录</h2><ul>{items}</ul></nav>')
    parts.append(body)

    head_extra = ""
    if not args.offline:
        if r.has_mermaid:
            head_extra += MERMAID_JS
        if r.has_math:
            head_extra += KATEX_JS
    body_cls = ' class="page-break"' if args.page_break else ""
    doc = (f'<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
           f'<title>{html.escape(title)}</title><style>{CSS}</style>{head_extra}</head>'
           f'<body{body_cls}>{"".join(parts)}</body></html>')
    return doc, title, bool(head_extra)


# ---------------------------------------------------------------------------
# 浏览器打印
# ---------------------------------------------------------------------------

def find_browser(explicit: str | None) -> str | None:
    if explicit:
        return explicit
    env = os.environ.get("MD2PDF_BROWSER")
    if env:
        return env
    cands: list[Path] = []
    if os.name == "nt":
        for var in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
            base = os.environ.get(var)
            if base:
                cands += [Path(base) / "Microsoft/Edge/Application/msedge.exe",
                          Path(base) / "Google/Chrome/Application/chrome.exe",
                          Path(base) / "Chromium/Application/chrome.exe"]
    elif sys.platform == "darwin":
        cands += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                  Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
                  Path("/Applications/Chromium.app/Contents/MacOS/Chromium")]
    for c in cands:
        if c.exists():
            return str(c)
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                 "microsoft-edge", "microsoft-edge-stable", "msedge", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    return None


def print_pdf(browser: str, html_path: Path, pdf_path: Path, wait_ms: int, need_js: bool) -> None:
    profile = tempfile.mkdtemp(prefix="md2pdf-profile-")
    if pdf_path.exists():
        pdf_path.unlink()
    cmd = [browser, "--headless=new", "--disable-gpu", "--no-sandbox", "--no-first-run",
           "--no-default-browser-check", "--disable-extensions", "--disable-sync",
           f"--user-data-dir={profile}", "--no-pdf-header-footer"]
    if need_js and wait_ms > 0:
        cmd.append(f"--virtual-time-budget={wait_ms}")
    cmd.extend([f"--print-to-pdf={pdf_path}", html_path.as_uri()])
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180,
                              encoding="utf-8", errors="replace")
        for _ in range(50):  # 部分平台进程返回后文件稍晚落盘
            if pdf_path.exists() and pdf_path.stat().st_size > 0:
                break
            time.sleep(0.2)
        if not (pdf_path.exists() and pdf_path.stat().st_size > 0):
            raise RuntimeError("浏览器未生成 PDF。\n命令：" + " ".join(cmd) +
                               f"\n退出码：{proc.returncode}\n输出：{proc.stderr[-2000:]}")
    finally:
        shutil.rmtree(profile, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="把学习攻略 Markdown 转成 PDF（零第三方依赖）")
    ap.add_argument("input", help="输入的 Markdown 文件")
    ap.add_argument("-o", "--output", help="输出 PDF 路径（默认与输入同名）")
    ap.add_argument("--title", help="封面标题（默认取第一个一级标题）")
    ap.add_argument("--subtitle", help="封面副标题")
    ap.add_argument("--no-cover", action="store_true", help="不生成封面")
    ap.add_argument("--no-toc", action="store_true", help="不生成目录")
    ap.add_argument("--page-break", action="store_true", help="每个二级标题另起一页")
    ap.add_argument("--offline", action="store_true", help="不加载 Mermaid/KaTeX 在线脚本")
    ap.add_argument("--keep-html", action="store_true", help="同时保留中间 HTML 文件")
    ap.add_argument("--browser", help="Chromium 内核浏览器可执行文件路径")
    ap.add_argument("--wait", type=int, default=8000, help="等待脚本渲染的虚拟时间（毫秒）")
    args = ap.parse_args()

    src = Path(args.input).resolve()
    if not src.exists():
        print(f"[错误] 找不到文件：{src}", file=sys.stderr)
        return 2
    out = Path(args.output).resolve() if args.output else src.with_suffix(".pdf")
    out.parent.mkdir(parents=True, exist_ok=True)

    doc, title, need_js = build_html(src.read_text(encoding="utf-8"), src.parent, args)

    browser = find_browser(args.browser)
    if not browser:
        fallback = out.with_suffix(".html")
        fallback.write_text(doc, encoding="utf-8")
        print("[错误] 未找到 Edge/Chrome/Chromium。已生成 HTML：" + str(fallback) +
              "\n可用浏览器打开后「打印 → 另存为 PDF」，或用 --browser 指定浏览器路径。", file=sys.stderr)
        return 3

    tmp_dir = Path(tempfile.mkdtemp(prefix="md2pdf-"))
    html_path = tmp_dir / "guide.html"
    html_path.write_text(doc, encoding="utf-8")
    try:
        print_pdf(browser, html_path, out, args.wait, need_js)
    except Exception as e:  # noqa: BLE001
        print(f"[错误] {e}", file=sys.stderr)
        return 1
    finally:
        if args.keep_html:
            shutil.copy(html_path, out.with_suffix(".html"))
        shutil.rmtree(tmp_dir, ignore_errors=True)

    print(f"[完成] {title} -> {out} ({out.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
