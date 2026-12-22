"""cards.json 을 HTML 카드로 디자인하고 PNG 이미지로 저장한다.

사용법 (프로젝트 최상위에서)
  python3 .claude/skills/cardnew/scripts/render.py output/폴더 --record   # 팩트체크한 문구를 기록
  python3 .claude/skills/cardnew/scripts/render.py output/폴더 [--force]
  → 폴더에 cards.html, 01.png~08.png(1080x1350), overview.png

factcheck.json 이 없거나 통과하지 못한 주장이 있거나,
--record 뒤에 문구가 바뀌었으면 만들지 않는다.
파이썬 표준 라이브러리와 Chrome/Chromium/Edge 만 쓴다.
"""
import argparse
import html
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

W, H, COUNT = 1080, 1350, 8
SPARE = 200  # 새 헤드리스 모드는 창 높이보다 화면이 작다. 넉넉히 찍고 아래를 잘라 낸다
TIMEOUT = 90
BROWSER_PATHS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]
BROWSER_NAMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"]

# 바탕(paper) / 글자(ink) / 주색(main) / 주색 위 글자(on) / 강조(pop)
THEMES = {
    "cobalt": ("#EEF2FB", "#101A3A", "#1F45D8", "#FFFFFF", "#FFD84A"),
    "forest": ("#EDF4EC", "#10281D", "#14613F", "#FFFFFF", "#C8F169"),
    "tangerine": ("#FFF1E6", "#33160A", "#F2591C", "#2A0F04", "#FFFFFF"),
    "plum": ("#F6EEF5", "#2A1030", "#6B2377", "#FFFFFF", "#FFB3A1"),
}

# layout 별 필수 항목
LAYOUTS = {
    "cover": ("title",),
    "text": ("title", "body"),
    "number": ("value", "title"),
    "list": ("title", "items"),
    "steps": ("title", "items"),
    "compare": ("title", "left", "right"),
    "closing": ("title",),
}
# 있어도 되는 항목. 여기 없는 항목은 그려지지 않으므로 오류로 알린다
OPTIONAL = {"cover": ("sub",), "number": ("body",), "closing": ("body",)}

CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: Pretendard, "Apple SD Gothic Neo", "Noto Sans CJK KR", "Noto Sans KR",
       "Malgun Gothic", sans-serif; background: #d9dbe0; -webkit-font-smoothing: antialiased; }
.card { width: 1080px; height: 1350px; padding: 96px 88px 72px; display: flex; flex-direction: column;
        background: var(--paper); color: var(--ink); overflow: hidden; word-break: keep-all;
        overflow-wrap: anywhere; }
.main { flex: 1; min-height: 0; display: flex; flex-direction: column; overflow: hidden; }
.foot { height: 44px; margin-top: 40px; display: flex; justify-content: space-between; align-items: flex-end;
        gap: 40px; font-size: 26px; line-height: 1.3; }
.foot span:first-child { opacity: .72; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.page { font-weight: 700; font-variant-numeric: tabular-nums; }
h2 { font-size: 84px; line-height: 1.26; font-weight: 800; letter-spacing: -.03em; text-wrap: balance; }
p { font-size: 48px; line-height: 1.55; letter-spacing: -.015em; text-wrap: pretty; }
em { font-style: normal; color: var(--main); }
.keep { display: inline-block; }

.cover, .closing, .number { background: var(--main); color: var(--on); }
.cover em, .closing em, .number em { color: var(--pop); }
.cover .main { justify-content: flex-end; }
.cover h2 { font-size: 116px; line-height: 1.17; font-weight: 900; letter-spacing: -.045em; }
.cover p { margin-top: 44px; font-size: 50px; line-height: 1.45; }

.text .main { justify-content: space-between; }
.text h2 { font-size: 100px; line-height: 1.22; }
.text p { font-size: 54px; padding-top: 44px; border-top: 6px solid var(--main); }

.number .main { justify-content: center; }
.number .value { font-weight: 900; line-height: 1.05; letter-spacing: -.055em; color: var(--pop);
                 white-space: nowrap; margin-bottom: 48px; }
.number h2 { font-size: 72px; }
.number p { margin-top: 36px; }

ol, ul { list-style: none; margin-top: auto; }
li { font-size: 54px; line-height: 1.42; font-weight: 600; letter-spacing: -.02em; padding: 38px 0;
     border-top: 2px solid color-mix(in srgb, var(--ink) 22%, transparent); }
li:last-child { padding-bottom: 0; }
.steps li { display: grid; grid-template-columns: 92px 1fr; align-items: baseline; }
.steps li b { font-size: 64px; line-height: 1; font-weight: 900; color: var(--main); }

.pair { flex: 1; margin-top: 64px; display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }
.pair div { padding: 48px 40px; border-radius: 12px; background: #fff; display: flex; flex-direction: column;
            gap: 32px; }
.pair div + div { background: var(--main); color: var(--on); }
.pair b { font-size: 60px; line-height: 1.25; font-weight: 800; letter-spacing: -.03em; }
.pair p { font-size: 50px; line-height: 1.45; }

.closing .main { justify-content: center; }
.closing h2 { font-size: 96px; line-height: 1.24; font-weight: 900; }
.closing p { margin-top: 48px; }

/* 기본: 한눈에 보기 / #c3: 3장만 / #measure: 원래 크기로 전부 */
body.grid { display: grid; grid-template-columns: repeat(4, 432px); gap: 24px; padding: 24px; width: 1848px; }
body.grid .card { zoom: .4; }
body.single { background: none; }
body.single .card { display: none; }
body.single .card.on { display: flex; }
"""

JS = """
const h = location.hash.slice(1), cards = [...document.querySelectorAll('.card')];
if (/^c\\d+$/.test(h)) { document.body.className = 'single'; cards[h.slice(1) - 1].classList.add('on'); }
else if (h !== 'measure') document.body.className = 'grid';
else {
  const bad = cards.flatMap((c, i) => {
    const m = c.querySelector('.main'), src = c.querySelector('.foot span');
    // 가운데·아래 정렬은 위로도 넘치므로 scrollHeight 대신 실제 위치를 비교한다
    const box = m.getBoundingClientRect();
    const over = [...m.querySelectorAll('*')].some(e => {
      const r = e.getBoundingClientRect();
      const p = e.closest('.pair > div'), q = p && p.getBoundingClientRect();
      return r.top < box.top - 12 || r.bottom > box.bottom + 12 || r.right > box.right + 2
        || (e.className === 'value' && e.scrollWidth > e.clientWidth + 1)
        || (q && p !== e && (r.bottom > q.bottom - 20 || r.right > q.right));
    });
    return over || src.scrollWidth > src.clientWidth + 1 ? [i + 1] : [];
  });
  document.body.dataset.overflow = bad.join(',') || 'none';
}
"""


def load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        sys.exit(f"파일이 없습니다: {path.name}")
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        sys.exit(f"JSON을 읽을 수 없습니다: {path.name} ({e})")


def check_cards(data):
    errors = []
    cards = data.get("cards") if isinstance(data, dict) else None
    if not isinstance(cards, list) or len(cards) != COUNT or not all(isinstance(c, dict) for c in cards):
        sys.exit(f"cards.json 의 cards 는 객체 {COUNT}개여야 합니다.")
    if not str(data.get("message") or "").strip():
        errors.append("핵심 메시지(message)가 비어 있습니다")
    if str(data.get("theme", "cobalt")) not in THEMES:
        errors.append(f"theme 은 {', '.join(THEMES)} 중 하나여야 합니다")
    for i, c in enumerate(cards, 1):
        layout = c.get("layout")
        if not isinstance(layout, str) or layout not in LAYOUTS:
            errors.append(f"{i}장: 모르는 layout '{layout}'")
            continue
        if (layout == "cover") != (i == 1) or (layout == "closing") != (i == COUNT):
            errors.append(f"{i}장: cover 는 1장, closing 은 {COUNT}장에만 씁니다")
        errors += [f"{i}장: {key} 가 없습니다" for key in LAYOUTS[layout] if c.get(key) in (None, "", [], {})]
        known = {"layout", "source", *LAYOUTS[layout], *OPTIONAL.get(layout, ())}
        errors += [f"{i}장: {layout} 에서는 {key} 가 그려지지 않습니다" for key in c if key not in known]
        if layout == "number" and not c.get("source"):
            errors.append(f"{i}장: 수치에는 source 가 필요합니다")
        items = c.get("items")
        if layout in ("list", "steps") and items and not (
                isinstance(items, list) and 2 <= len(items) <= 4 and all(isinstance(x, str) for x in items)):
            errors.append(f"{i}장: items 는 문장 2~4개여야 합니다")
        if layout == "compare":
            errors += [f"{i}장: {s} 에 label 과 text 가 필요합니다" for s in ("left", "right")
                       if c.get(s) and not (isinstance(c[s], dict) and c[s].get("label") and c[s].get("text"))]
        plain = json.dumps({k: v for k, v in c.items() if k != "title"}, ensure_ascii=False)
        if "**" in plain or str(c.get("title", "")).count("**") not in (0, 2):
            errors.append(f"{i}장: **강조** 는 title 에서 한 번만 쓸 수 있습니다")
        if layout == "number" and len(str(c.get("value", ""))) > 8:
            errors.append(f"{i}장: value 는 8자 이하여야 합니다")
    if errors:
        sys.exit("cards.json 을 고쳐 주세요:\n- " + "\n- ".join(errors))
    return cards


def check_facts(facts, cards):
    if not isinstance(facts, list) or not all(isinstance(f, dict) for f in facts):
        sys.exit("factcheck.json 은 객체 목록이어야 합니다.")
    errors = []
    for f in facts:
        name = f"{f.get('card')}장 '{f.get('claim', '')}'"
        if type(f.get("card")) is not int or not 1 <= f["card"] <= COUNT:
            errors.append(f"{name}: card 는 1~{COUNT} 숫자여야 합니다")
            continue
        if not str(f.get("claim") or "").strip():
            errors.append(f"{name}: claim 이 비어 있습니다")
        if f.get("verdict") not in ("확인", "의견", "제공"):
            errors.append(f"{name}: 판정이 '{f.get('verdict')}' 입니다")
        elif f["verdict"] == "확인" and not re.match(r"https?://[^\s/]+\.[^\s/]+", str(f.get("source") or "")):
            errors.append(f"{name}: 출처 URL이 없습니다")
    seen = {f["card"] for f in facts if type(f.get("card")) is int}
    errors += [f"{i}장: 팩트체크 기록이 없습니다" for i in range(1, COUNT + 1) if i not in seen]
    proven = {f["card"] for f in facts if type(f.get("card")) is int and f.get("verdict") in ("확인", "제공")}
    errors += [f"{i}장: 출처가 있는 장인데 '확인'이나 '제공' 판정이 없습니다" for i, c in enumerate(cards, 1)
               if c.get("source") and i in seen and i not in proven]
    if errors:
        sys.exit("팩트체크를 통과하지 못했습니다:\n- " + "\n- ".join(errors))
    given = sorted({f["card"] for f in facts if f["verdict"] == "제공"})
    if given:
        print(f"알림: 웹에서 확인하지 못한 사용자 제공 내용이 있습니다: {', '.join(map(str, given))}장")


def snapshot(data):
    """카드에 그려지는 글. 팩트체크 뒤 바뀌었는지 비교하는 기준이다."""
    return {"brand": data.get("brand") or "", "cards": data["cards"]}


def check_unchanged(data, checked):
    """팩트체크한 뒤 바뀐 장이 있으면 멈춘다."""
    if not isinstance(checked, dict) or len(checked.get("cards") or []) != COUNT:
        sys.exit("checked.json 이 올바르지 않습니다. 팩트체크 뒤 --record 를 다시 실행하세요.")
    changed = [str(i) for i, (now, old) in enumerate(zip(data["cards"], checked["cards"]), 1) if now != old]
    if snapshot(data)["brand"] != checked.get("brand"):
        sys.exit("팩트체크 뒤에 brand 가 바뀌었습니다. 사용자가 준 이름인지 확인하고 --record 를 실행하세요.")
    if changed:
        sys.exit(f"팩트체크 뒤에 문구가 바뀌었습니다: {', '.join(changed)}장. "
                 "그 장을 다시 팩트체크해 factcheck.json 을 고치고 --record 를 실행하세요.")


def esc(text):
    # "50%로" 가 % 뒤에서 줄이 갈라지지 않게 보이지 않는 연결 문자(U+2060)를 넣는다
    text = re.sub(r"([%℃])(?=[가-힣])", "\\1\u2060", str(text))
    return html.escape(text).replace("\n", "<br>")


def rich(text):
    # 강조한 말과 붙어 있는 조사가 다른 줄로 갈라지지 않게 함께 묶는다
    return re.sub(r"([^\s<>*]*)\*\*(.+?)\*\*([^\s<>*]*)", r'<span class="keep">\1<em>\2</em>\3</span>', esc(text))


def card_html(c, i, brand):
    layout = c["layout"]
    title, body = f"<h2>{rich(c['title'])}</h2>", ""
    text = c.get("sub") if layout == "cover" else c.get("body")
    if text:
        body = f"<p>{esc(text)}</p>"
    if layout == "number":
        value = str(c["value"])
        # 한글은 한 칸, 숫자와 기호는 약 0.62칸으로 보고 폭(904px)에 맞춘다
        units = sum(1 if ord(ch) > 0x1100 else 0.62 for ch in value)
        size = min(330, int(880 / units))
        body = f'<div class="value" style="font-size:{size}px">{esc(value)}</div>{title}{body}'
    elif layout in ("list", "steps"):
        tag = "ol" if layout == "steps" else "ul"
        rows = "".join(f"<li><b>{n}</b><span>{esc(x)}</span></li>" if layout == "steps" else f"<li>{esc(x)}</li>"
                       for n, x in enumerate(c["items"], 1))
        body = f"{title}<{tag}>{rows}</{tag}>"
    elif layout == "compare":
        sides = "".join(f"<div><b>{esc(c[s]['label'])}</b><p>{esc(c[s]['text'])}</p></div>" for s in ("left", "right"))
        body = f'{title}<section class="pair">{sides}</section>'
    else:
        body = title + body
    note = f"출처: {c['source']}" if c.get("source") else brand
    return (f'<article class="card {layout}"><div class="main">{body}</div>'
            f'<div class="foot"><span>{esc(note)}</span><span class="page">{i}/{COUNT}</span></div></article>')


def build_html(data, cards):
    names = ("paper", "ink", "main", "on", "pop")
    colors = ";".join(f"--{n}:{v}" for n, v in zip(names, THEMES[data.get("theme", "cobalt")]))
    brand = data.get("brand") or ""
    return (f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>{esc(data.get("topic", "카드뉴스"))}</title>'
            f"<style>:root{{{colors}}}{CSS}</style></head><body>"
            f"{''.join(card_html(c, i, brand) for i, c in enumerate(cards, 1))}<script>{JS}</script></body></html>")


def find_browser():
    return (next((p for p in BROWSER_PATHS if Path(p).exists()), None)
            or next(filter(None, map(shutil.which, BROWSER_NAMES)), None))


def chrome(browser, *args):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) if sys.version_info >= (3, 10) \
            else tempfile.TemporaryDirectory() as profile:
        try:
            return subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                                   "--force-device-scale-factor=1", f"--user-data-dir={profile}", *args],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            sys.exit(f"브라우저가 {TIMEOUT}초 안에 끝나지 않았습니다.")


def crop_png(path, width, height):
    """PNG 위쪽 height 줄만 남긴다. 줄 필터는 윗줄만 참조하므로 아래를 잘라도 된다."""
    data = path.read_bytes()
    pos, head, idat = 8, None, b""
    while pos < len(data):
        size, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + size]
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            idat += chunk
        pos += size + 12
    w, h, depth, color, _, _, interlace = head
    if w != width or h < height or depth != 8 or interlace or color not in (2, 6):
        sys.exit(f"예상과 다른 이미지입니다: {path.name} ({w}x{h})")
    row = 1 + w * (3 if color == 2 else 4)
    raw = zlib.decompress(idat)[:row * height]

    def pack(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    path.write_bytes(data[:8] + pack(b"IHDR", struct.pack(">IIBBBBB", w, height, depth, color, 0, 0, 0))
                     + pack(b"IDAT", zlib.compress(raw, 9)) + pack(b"IEND", b""))


def shoot(browser, url, path, width, height):
    r = chrome(browser, f"--window-size={width},{height + SPARE}", f"--screenshot={path}", url)
    if not path.exists():
        tail = "\n".join((r.stderr or "").strip().splitlines()[-5:])
        sys.exit(f"이미지 저장 실패: {path.name} (종료 코드 {r.returncode})\n{tail}")
    crop_png(path, width, height)


def main():
    ap = argparse.ArgumentParser(description="cards.json 을 카드뉴스 이미지로 만든다.")
    ap.add_argument("folder", help="cards.json 과 factcheck.json 이 있는 폴더")
    ap.add_argument("--force", action="store_true", help="이미 있는 이미지를 새로 만든다")
    ap.add_argument("--record", action="store_true", help="팩트체크를 마친 문구를 checked.json 에 기록한다")
    args = ap.parse_args()
    folder = Path(args.folder).resolve()
    data = load(folder / "cards.json")
    cards = check_cards(data)
    check_facts(load(folder / "factcheck.json"), cards)
    if args.record:
        (folder / "checked.json").write_text(json.dumps(snapshot(data), ensure_ascii=False, indent=1), encoding="utf-8")
        print("팩트체크한 문구를 기록했습니다: checked.json")
        return
    check_unchanged(data, load(folder / "checked.json"))

    page = folder / "cards.html"
    images = [folder / f"{i:02d}.png" for i in range(1, COUNT + 1)] + [folder / "overview.png"]
    if not args.force and any(p.exists() for p in [page, *images]):
        sys.exit("이미 만든 카드가 있습니다. 새 폴더를 쓰거나, 다시 만들려면 --force 를 붙이세요.")
    # 임시 폴더에 다 만든 뒤 한꺼번에 바꾼다. 실패하면 이전 결과가 그대로 남는다
    with tempfile.TemporaryDirectory(prefix=".render-", dir=folder) as tmp:
        make(data, cards, Path(tmp), page, images)
    print(f"저장: {folder.name}/ 에 카드 {COUNT}장({W}x{H}), overview.png, cards.html")


def make(data, cards, tmp, page, images):
    draft = tmp / page.name
    draft.write_text(build_html(data, cards), encoding="utf-8")

    browser = find_browser()
    if not browser:
        for p in images:  # 새 HTML 옆에 옛 이미지를 남기지 않는다
            p.unlink(missing_ok=True)
        draft.replace(page)
        sys.exit(f"Chrome/Chromium/Edge 가 없어 이미지는 만들지 못했습니다. {page.name} 은 저장했습니다.")
    if sys.platform.startswith("linux") and shutil.which("fc-list") and not subprocess.run(
            ["fc-list", ":lang=ko"], capture_output=True, text=True).stdout.strip():
        sys.exit("한글 글꼴이 없습니다. fonts-noto-cjk 를 설치하세요.")

    url = draft.as_uri()
    found = re.search(r'data-overflow="([^"]*)"', chrome(browser, "--dump-dom", url + "#measure").stdout)
    if not found:
        sys.exit("글 넘침 검사를 하지 못했습니다. 다시 실행해 보세요.")
    if found.group(1) != "none":
        sys.exit(f"글이 넘칩니다: {found.group(1)}장. 문구(또는 출처 표기)를 줄이고 다시 실행하세요.")

    jobs = [(f"{url}#c{i}", tmp / p.name, W, H) for i, p in enumerate(images[:COUNT], 1)]
    jobs.append((url, tmp / images[-1].name, 1848, 1152))
    with ThreadPoolExecutor(3) as pool:  # 브라우저를 한 번에 3개까지만 띄운다
        list(pool.map(lambda job: shoot(browser, *job), jobs))
    for p in [page, *images]:
        (tmp / p.name).replace(p)


if __name__ == "__main__":
    main()
