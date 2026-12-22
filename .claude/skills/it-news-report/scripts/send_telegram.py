"""텔레그램 봇으로 보고서를 보낸다.

사용법
  python3 send_telegram.py 보고서.md            # 본문을 메시지로 보내고 파일도 첨부
  python3 send_telegram.py 보고서.md --no-file  # 메시지만
  python3 send_telegram.py 보고서.md --dry-run  # 보내지 않고 나눠질 메시지만 출력
  python3 send_telegram.py --chat-id            # 봇에게 말을 건 채팅방 ID 확인

비밀값은 day6/.env 에서 읽는다.
  TELEGRAM_BOT_TOKEN=123456:ABC...
  TELEGRAM_CHAT_ID=123456789
기록(send_log.txt)과 화면 출력에는 토큰을 남기지 않는다.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

DAY6 = Path(__file__).resolve().parents[4]  # day6/.claude/skills/it-news-report/scripts
ENV_FILE = DAY6 / ".env"
LOG_FILE = DAY6 / "send_log.txt"
LIMIT = 4000  # 텔레그램 메시지 한도는 4096자, 여유를 둔다


def load_env():
    env = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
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
    req = urllib.request.Request(url, data=body, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        raise RuntimeError(f"{method} 실패 (HTTP {e.code}): {detail}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"{method} 접속 실패: {e.reason}") from None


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
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat_id}\r\n'.encode(),
        (f'--{boundary}\r\nContent-Disposition: form-data; name="document"; '
         f'filename="{path.name}"\r\nContent-Type: text/markdown\r\n\r\n').encode("utf-8"),
        path.read_bytes(),
        f"\r\n--{boundary}--\r\n".encode(),
    ]
    return api(token, "sendDocument", body=b"".join(parts),
               headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})


def show_chat_ids(token):
    res = api(token, "getUpdates")
    seen = {}
    for u in res.get("result", []):
        msg = u.get("message") or u.get("channel_post") or {}
        chat = msg.get("chat")
        if chat:
            seen[chat["id"]] = chat.get("title") or chat.get("first_name") or chat.get("username")
    if not seen:
        print("받은 메시지가 없습니다. 텔레그램에서 봇에게 아무 메시지나 보낸 뒤 다시 실행하세요.")
    for cid, name in seen.items():
        print(f"TELEGRAM_CHAT_ID={cid}   ({name})")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("report", nargs="?", help="보낼 보고서 파일(.md)")
    p.add_argument("--no-file", action="store_true", help="파일 첨부 없이 메시지만 보냄")
    p.add_argument("--dry-run", action="store_true", help="보내지 않고 미리보기")
    p.add_argument("--chat-id", action="store_true", help="채팅방 ID 확인")
    a = p.parse_args()

    env = load_env()
    token = env.get("TELEGRAM_BOT_TOKEN")
    chat_id = env.get("TELEGRAM_CHAT_ID")

    if a.chat_id:
        if not token:
            sys.exit("day6/.env 에 TELEGRAM_BOT_TOKEN 이 없습니다.")
        show_chat_ids(token)
        return

    if not a.report:
        p.error("보고서 파일을 지정하세요.")
    path = Path(a.report)
    if not path.exists():
        sys.exit(f"파일이 없습니다: {path.name}")
    chunks = split_text(path.read_text(encoding="utf-8").strip())

    if a.dry_run:
        for c in chunks:
            print(c)
            print("-" * 40)
        print(f"[미리보기] 메시지 {len(chunks)}개, 파일 첨부: {'아니오' if a.no_file else path.name}")
        return

    missing = [k for k, v in (("TELEGRAM_BOT_TOKEN", token), ("TELEGRAM_CHAT_ID", chat_id)) if not v]
    if missing:
        sys.exit(f"day6/.env 에 {', '.join(missing)} 가 없습니다.")

    try:
        for c in chunks:
            api(token, "sendMessage", {"chat_id": chat_id, "text": c,
                                       "disable_web_page_preview": True})
        if not a.no_file:
            send_document(token, chat_id, path)
    except RuntimeError as e:
        msg = str(e).replace(token, "***")
        log(f"실패  {path.name}  {msg}")
        sys.exit(f"전송 실패: {msg}")

    log(f"성공  {path.name}  메시지 {len(chunks)}개{'' if a.no_file else ' + 파일'}")
    print(f"전송 완료: 메시지 {len(chunks)}개{'' if a.no_file else ', 파일 1개'}")


if __name__ == "__main__":
    main()
