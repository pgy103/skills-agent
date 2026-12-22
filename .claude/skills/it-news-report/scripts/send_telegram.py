"""텔레그램 봇으로 보고서를 보낸다.

사용법 (프로젝트 최상위에서)
  python3 .claude/skills/it-news-report/scripts/send_telegram.py 보고서.md            # 메시지 + 파일 첨부(같은 이름 PDF가 있으면 PDF)
  python3 .claude/skills/it-news-report/scripts/send_telegram.py 보고서.md --no-file  # 메시지만
  python3 .claude/skills/it-news-report/scripts/send_telegram.py 보고서.md --dry-run  # 보내지 않고 미리보기
  python3 .claude/skills/it-news-report/scripts/send_telegram.py --chat-id            # 채팅방 ID 확인

비밀값은 프로젝트 최상위(.claude 폴더가 있는 곳)의 .env 에서 읽는다.
  TELEGRAM_BOT_TOKEN=123456:ABC...
  TELEGRAM_CHAT_ID=123456789
화면 출력과 기록(send_log.txt)에는 토큰을 남기지 않는다.
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]  # <ROOT>/.claude/skills/it-news-report/scripts
ENV_FILE = ROOT / ".env"
LOG_FILE = ROOT / "send_log.txt"
LIMIT = 4000  # 텔레그램 메시지 한도는 4096자, 여유를 둔다
TOKEN_RE = re.compile(r"\d+:[A-Za-z0-9_-]{20,}")
CHAT_RE = re.compile(r"-?\d+|@[A-Za-z0-9_]{5,}")


class SendError(Exception):
    """토큰이 들어가지 않은 오류 메시지만 담는다."""


def load_env():
    env = {}
    if not ENV_FILE.exists():
        return env
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip()
        if v[:1] in "\"'" and v[:1] and v.count(v[0]) >= 2:
            v = v[1:v.index(v[0], 1)]  # 따옴표 안만
        else:
            v = v.split()[0] if v.split() else ""  # 첫 단어만: 뒤에 붙은 주석·(이름) 등은 버린다
        env[k.strip()] = v
    return env


def log(msg):
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(f"{stamp}  {msg}\n")


def api(token, method, data=None, body=None, headers=None):
    url = f"https://api.telegram.org/bot{token}/{method}"
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers = {"Content-Type": "application/json"}
    try:
        req = urllib.request.Request(url, data=body, headers=headers or {})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode("utf-8", "replace")).get("description", "")
        except Exception:
            detail = ""
        raise SendError(f"{method} 실패 (HTTP {e.code}) {detail}".strip()) from None
    except urllib.error.URLError as e:
        reason = e.reason if isinstance(e.reason, str) else type(e.reason).__name__
        raise SendError(f"{method} 접속 실패: {reason}") from None
    except Exception as e:  # 시간 초과, 잘못된 URL 등. 메시지에 URL(토큰)이 들어갈 수 있어 종류만 알린다
        raise SendError(f"{method} 실패: {type(e).__name__}") from None


def split_text(text):
    """빈 줄(문단) 기준으로 LIMIT 안에 들어가게 나눈다."""
    chunks, cur = [], ""
    for para in text.split("\n\n"):
        while len(para) > LIMIT:  # 문단 하나가 너무 길면 강제로 자른다
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(para[:LIMIT])
            para = para[LIMIT:]
        add = para if not cur else cur + "\n\n" + para
        if len(add) > LIMIT:
            chunks.append(cur)
            cur = para
        else:
            cur = add
    if cur.strip():
        chunks.append(cur)
    if len(chunks) > 1:
        chunks = [f"({i}/{len(chunks)})\n{c}" for i, c in enumerate(chunks, 1)]
    return chunks


def send_document(token, chat_id, path):
    boundary = uuid.uuid4().hex
    ctype = "application/pdf" if path.suffix.lower() == ".pdf" else "text/markdown"
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat_id}\r\n'.encode(),
        (f'--{boundary}\r\nContent-Disposition: form-data; name="document"; '
         f'filename="{path.name}"\r\nContent-Type: {ctype}\r\n\r\n').encode("utf-8"),
        path.read_bytes(),
        f"\r\n--{boundary}--\r\n".encode(),
    ]
    return api(token, "sendDocument", body=b"".join(parts),
               headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})


def check_token(token):
    if not token:
        sys.exit(".env 에 TELEGRAM_BOT_TOKEN 이 없습니다.")
    if not TOKEN_RE.fullmatch(token):
        sys.exit(".env 의 TELEGRAM_BOT_TOKEN 형식이 맞지 않습니다(숫자:영문 형태). 공백·따옴표·주석을 확인하세요.")


def show_chat_ids(token):
    try:
        res = api(token, "getUpdates")
    except SendError as e:
        sys.exit(f"채팅방 확인 실패: {e}")
    seen = {}
    for u in res.get("result", []):
        msg = u.get("message") or u.get("channel_post") or {}
        chat = msg.get("chat")
        if chat:
            seen[chat["id"]] = chat.get("title") or chat.get("first_name") or chat.get("username")
    if not seen:
        print("받은 메시지가 없습니다. 텔레그램에서 봇에게 아무 메시지나 보낸 뒤 다시 실행하세요.")
    for cid, name in seen.items():
        print(f"# {name}")
        print(f"TELEGRAM_CHAT_ID={cid}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("report", nargs="?", help="보낼 보고서 파일(.md)")
    p.add_argument("--no-file", action="store_true", help="파일 첨부 없이 메시지만 보냄")
    p.add_argument("--dry-run", action="store_true", help="보내지 않고 미리보기")
    p.add_argument("--chat-id", action="store_true", help="채팅방 ID 확인")
    a = p.parse_args()

    env = load_env()
    token = env.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = env.get("TELEGRAM_CHAT_ID", "")

    if a.chat_id:
        check_token(token)
        show_chat_ids(token)
        return

    if not a.report:
        p.error("보고서 파일을 지정하세요.")
    path = Path(a.report)
    if path.suffix.lower() == ".pdf":  # PDF를 줬으면 본문은 같은 이름의 .md 에서 읽는다
        path = path.with_suffix(".md")
    if not path.is_file():
        sys.exit(f"보고서 파일(.md)이 없습니다: {path.name}")
    try:
        text = path.read_text(encoding="utf-8").strip()
    except UnicodeDecodeError:
        sys.exit(f"UTF-8 텍스트가 아닙니다: {path.name}")
    chunks = split_text(text)
    if not chunks:
        sys.exit(f"보고서가 비어 있습니다: {path.name}")
    pdf = path.with_suffix(".pdf")
    attach = None if a.no_file else (pdf if pdf.is_file() else path)

    if a.dry_run:
        for c in chunks:
            print(c)
            print("-" * 40)
        print(f"[미리보기] 메시지 {len(chunks)}개, 파일 첨부: {attach.name if attach else '아니오'}")
        return

    check_token(token)
    if not chat_id:
        sys.exit(".env 에 TELEGRAM_CHAT_ID 가 없습니다.")
    if not CHAT_RE.fullmatch(chat_id):
        sys.exit(".env 의 TELEGRAM_CHAT_ID 형식이 맞지 않습니다(숫자). 공백·주석을 확인하세요.")

    sent = 0
    total = len(chunks) + (1 if attach else 0)
    try:
        for c in chunks:
            api(token, "sendMessage", {"chat_id": chat_id, "text": c,
                                       "disable_web_page_preview": True})
            sent += 1
        if attach:
            send_document(token, chat_id, attach)
            sent += 1
    except SendError as e:
        log(f"실패  {path.name}  {sent}/{total}개 보냄  {e}")
        sys.exit(f"전송 실패: {e}\n이미 {sent}/{total}개를 보냈습니다. 다시 보내면 앞부분이 중복됩니다.")

    log(f"성공  {path.name}  메시지 {len(chunks)}개{f' + {attach.name}' if attach else ''}")
    print(f"전송 완료: 메시지 {len(chunks)}개{f', 파일 {attach.name}' if attach else ''}")


if __name__ == "__main__":
    main()
