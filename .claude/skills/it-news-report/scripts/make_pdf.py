"""IT 뉴스 보고서(.md)를 A4 PDF로 만든다.

사용법
  python3 make_pdf.py reports/it_news_20261222.md
  → reports/it_news_20261222.pdf (이미 있으면 _2, _3 을 붙여 새로 만든다)

보고서 .md 를 HTML로 바꾼 뒤 Chrome 헤드리스로 인쇄한다(day4 report.py 와 같은 방식).
중간 HTML 은 PDF 옆에 같은 이름으로 남는다.
"""
import html
import re
import shutil
import subprocess
import sys
from pathlib import Path

CHROME_PATHS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]
URL_RE = re.compile(r"(https?://\S+)")

CSS = """
@page { size: A4; margin: 16mm 15mm; }
* { box-sizing: border-box; }
body { font-family: -apple-system, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif;
       color: #1f2328; font-size: 10.5pt; line-height: 1.6; margin: 0; }
h1 { font-size: 19pt; margin: 0 0 4px; }
.date { color: #57606a; margin-bottom: 18px; }
h2 { font-size: 13pt; border-bottom: 2px solid #1f2328; padding-bottom: 3px; margin: 22px 0 10px; }
ul { margin: 0; padding-left: 18px; }
li { margin: 3px 0; }
.item { border: 1px solid #d0d7de; border-radius: 6px; padding: 10px 14px; margin: 10px 0;
        break-inside: avoid; }
.item h3 { font-size: 11.5pt; margin: 0 0 6px; }
.num { color: #57606a; margin-right: 4px; }
.tag { display: inline-block; font-size: 8.5pt; font-weight: 600; background: #eaeef2;
       border-radius: 10px; padding: 1px 8px; margin-right: 6px; vertical-align: 1px; }
.label { font-weight: 600; }
.src { font-size: 9pt; color: #57606a; word-break: break-all; }
.src a { color: #0969da; text-decoration: none; }
.foot { margin-top: 24px; font-size: 9pt; color: #57606a; text-align: right; }
"""


def linkify(text):
    out, last = [], 0
    for m in URL_RE.finditer(text):
        out.append(html.escape(text[last:m.start()]))
        url = m.group(1)
        out.append(f'<a href="{html.escape(url)}">{html.escape(url)}</a>')
        last = m.end()
    out.append(html.escape(text[last:]))
    return "".join(out)


def bullet(text):
    """'무슨 일: ...' 처럼 앞에 이름표가 있으면 굵게."""
    m = re.match(r"^([^:：]{1,8})[:：]\s*(.*)$", text)
    if m and not text.startswith("http"):
        return f'<span class="label">{html.escape(m.group(1))}:</span> {linkify(m.group(2))}'
    return linkify(text)


def md_to_html(md):
    lines = md.splitlines()
    title = lines[0].strip() if lines else "IT 뉴스"
    head, _, date = title.partition("·")
    body = [f"<h1>{html.escape(head.strip())}</h1>"]
    if date:
        body.append(f'<div class="date">{html.escape(date.strip())}</div>')

    open_ul = open_item = False
    last_li = None  # 출처 다음 줄(들여쓴 링크)을 같은 항목에 붙이기 위해

    def close_ul():
        nonlocal open_ul
        if open_ul:
            body.append("</ul>")
            open_ul = False

    def close_item():
        nonlocal open_item
        close_ul()
        if open_item:
            body.append("</div>")
            open_item = False

    for raw in lines[1:]:
        line = raw.strip()
        if not line:
            continue
        if line.startswith("■"):
            close_item()
            body.append(f"<h2>{html.escape(line.lstrip('■ ').strip())}</h2>")
        elif re.match(r"^\d+\.\s", line):
            close_item()
            num, rest = line.split(".", 1)
            rest = rest.strip()
            tag = ""
            m = re.match(r"^\[([^\]]+)\]\s*(.*)$", rest)
            if m:
                tag, rest = f'<span class="tag">{html.escape(m.group(1))}</span>', m.group(2)
            body.append(f'<div class="item"><h3><span class="num">{num}.</span>{tag}{html.escape(rest)}</h3>')
            open_item = True
        elif line.startswith("- "):
            if not open_ul:
                body.append("<ul>")
                open_ul = True
            text = line[2:]
            cls = ' class="src"' if text.startswith("출처") else ""
            body.append(f"<li{cls}>{bullet(text)}</li>")
            last_li = len(body) - 1
        elif line.startswith("수집:"):
            close_item()
            body.append(f'<div class="foot">{html.escape(line)}</div>')
        elif open_ul and last_li is not None and URL_RE.search(line):
            body[last_li] = body[last_li][:-5] + "<br>" + linkify(line) + "</li>"
        else:
            close_ul()
            body.append(f"<p>{linkify(line)}</p>")
    close_item()

    return (f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">'
            f"<title>{html.escape(title)}</title><style>{CSS}</style></head>"
            f"<body>{''.join(body)}</body></html>")


def free_path(path):
    if not path.exists():
        return path
    n = 2
    while (p := path.with_name(f"{path.stem}_{n}{path.suffix}")).exists():
        n += 1
    return p


def main():
    if len(sys.argv) != 2:
        sys.exit("사용법: python3 make_pdf.py 보고서.md")
    src = Path(sys.argv[1]).resolve()
    if not src.exists():
        sys.exit(f"파일이 없습니다: {src.name}")

    browser = next((p for p in CHROME_PATHS if Path(p).exists()), None) or shutil.which("google-chrome")
    if not browser:
        sys.exit("Chrome/Edge를 찾지 못했습니다. HTML을 브라우저로 열어 Cmd+P → 'PDF로 저장'을 쓰세요.")

    pdf = free_path(src.with_suffix(".pdf"))
    html_path = pdf.with_suffix(".html")
    html_path.write_text(md_to_html(src.read_text(encoding="utf-8")), encoding="utf-8")

    subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}", html_path.as_uri()],
                   capture_output=True, timeout=120)
    if not pdf.exists() or pdf.stat().st_size == 0:
        sys.exit("PDF 저장 실패")
    print(f"PDF 저장: {pdf.name} ({pdf.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
