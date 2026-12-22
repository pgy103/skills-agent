"""IT 뉴스 보고서(.md)를 A4 PDF로 만든다.

사용법 (프로젝트 최상위에서)
  python3 .claude/skills/it-news-report/scripts/make_pdf.py reports/it_news_20261222.md
  → reports/it_news_20261222.pdf 와 중간 파일 .html

PDF 이름은 항상 보고서와 같다. 이미 있으면 덮어쓰지 않고 멈춘다.
보고서 .md 를 HTML로 바꾼 뒤 Chrome/Chromium/Edge 헤드리스로 인쇄한다.
"""
import argparse
import html
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

BROWSER_PATHS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]
BROWSER_NAMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"]
TIMEOUT = 120
URL_RE = re.compile(r"https?://[^\s<>\"']+")
TRAILING = ").,;:!?]"  # 링크 끝에 붙은 문장부호는 링크에서 뺀다
LABELS = ("무슨 일", "왜 중요", "출처")  # 굵은 이름표로 바꿀 이름

CSS = """
@page { size: A4; margin: 16mm 15mm; }
* { box-sizing: border-box; }
body { font-family: -apple-system, "Apple SD Gothic Neo", "Malgun Gothic",
       "Noto Sans CJK KR", "Noto Sans KR", "NanumGothic", sans-serif;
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
        url, end = m.group(0), m.end()
        while url and url[-1] in TRAILING:
            # 짝이 맞는 괄호는 주소의 일부(위키 주소 등)로 보고 남긴다
            if url[-1] == ")" and url.count("(") >= url.count(")"):
                break
            url, end = url[:-1], end - 1
        out.append(html.escape(text[last:m.start()]))
        out.append(f'<a href="{html.escape(url)}">{html.escape(url)}</a>')
        last = end
    out.append(html.escape(text[last:]))
    return "".join(out)


def bullet(text):
    """'무슨 일: ...' 처럼 정해진 이름표만 굵게 한다."""
    for label in LABELS:
        m = re.match(rf"^{label}\s*[:：]\s*(.*)$", text)
        if m:
            return f'<span class="label">{html.escape(label)}:</span> {linkify(m.group(1))}'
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


def find_browser():
    for p in BROWSER_PATHS:
        if Path(p).exists():
            return p
    for name in BROWSER_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def warn_if_no_korean_font():
    """리눅스에서 한글 글꼴이 없으면 PDF의 한글이 네모(□)로 깨진다."""
    if platform.system() != "Linux" or not shutil.which("fc-list"):
        return
    r = subprocess.run(["fc-list", ":lang=ko"], capture_output=True, text=True)
    if not r.stdout.strip():
        print("경고: 한글 글꼴이 없어 PDF의 한글이 깨질 수 있습니다. "
              "fonts-noto-cjk(또는 fonts-nanum)를 설치하세요.", file=sys.stderr)


def count_pages(pdf):
    """PDF의 쪽수. 알 수 없으면 0."""
    try:
        return len(re.findall(rb"/Type\s*/Page(?!s)", pdf.read_bytes()))
    except OSError:
        return 0


def main():
    ap = argparse.ArgumentParser(description="IT 뉴스 보고서(.md)를 A4 PDF로 만든다.")
    ap.add_argument("report", help="보고서 파일(.md)")
    src = Path(ap.parse_args().report).resolve()
    if not src.is_file():
        sys.exit(f"보고서 파일이 없습니다: {src.name}")
    if src.suffix.lower() != ".md":  # .html 등을 주면 중간 파일이 원본을 덮어쓰므로 막는다
        sys.exit(f"보고서는 .md 파일이어야 합니다: {src.name}")
    try:
        md = src.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        sys.exit(f"UTF-8 텍스트가 아닙니다: {src.name}")
    if not md.strip():
        sys.exit(f"보고서가 비어 있습니다: {src.name}")

    pdf, html_path = src.with_suffix(".pdf"), src.with_suffix(".html")
    if pdf.exists():
        sys.exit(f"이미 있습니다: {pdf.name} (덮어쓰지 않습니다. 새 보고서는 _2 를 붙인 .md 로 만드세요)")

    # 브라우저가 없어도 HTML은 남겨 직접 인쇄할 수 있게 한다
    html_path.write_text(md_to_html(md), encoding="utf-8")

    browser = find_browser()
    if not browser:
        sys.exit(f"Chrome/Chromium/Edge를 찾지 못했습니다. {html_path.name} 을 브라우저로 열어 "
                 "Cmd+P(Ctrl+P) → 'PDF로 저장'을 쓰세요.")
    warn_if_no_korean_font()

    try:
        r = subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            f"--print-to-pdf={pdf}", html_path.as_uri()],
                           capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        pdf.unlink(missing_ok=True)  # 반쯤 쓴 PDF가 다음 실행을 막지 않게
        sys.exit(f"PDF 저장 실패: 브라우저가 {TIMEOUT}초 안에 끝나지 않았습니다. "
                 f"{html_path.name} 을 브라우저로 열어 직접 저장하세요.")

    if not pdf.exists() or pdf.stat().st_size == 0:
        pdf.unlink(missing_ok=True)
        tail = "\n".join((r.stderr or "").strip().splitlines()[-5:])
        sys.exit(f"PDF 저장 실패 (종료 코드 {r.returncode})" + (f"\n{tail}" if tail else ""))
    pages = count_pages(pdf)
    print(f"PDF 저장: {pdf.name} ({pdf.stat().st_size // 1024} KB" + (f", {pages}쪽)" if pages else ")"))


if __name__ == "__main__":
    main()
