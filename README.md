# skills-agent

Claude Code에서 쓰는 스킬과 서브에이전트 모음입니다.

## 구성

| 경로 | 종류 | 하는 일 |
|---|---|---|
| `.claude/skills/it-news-report/` | 스킬 | 오늘의 IT 뉴스를 웹에서 검색해 한국어 보고서로 정리하고 PDF로 저장합니다. 요청하면 텔레그램으로도 보냅니다. |
| `.claude/skills/cardnew/` | 스킬 | 주제 하나로 8장짜리 카드뉴스를 만듭니다(자료조사 → 핵심 메시지 → 문구 → 팩트체크 → HTML 디자인 → PNG). |
| `.claude/agents/card-researcher.md` | 서브에이전트 | 카드뉴스 자료조사. 출처가 달린 사실 목록을 돌려줍니다. |
| `.claude/agents/card-factchecker.md` | 서브에이전트 | 카드뉴스 팩트체크. 장별로 주장을 검증합니다. |
| `.claude/agents/skill-reviewer.md` | 서브에이전트 | 스킬(SKILL.md와 scripts/)을 검토해 문제점과 고치는 법을 보고합니다. 파일은 고치지 않습니다. |

## 사용법

이 폴더(또는 이 `.claude/` 폴더를 복사한 프로젝트)에서 Claude Code를 실행합니다.

- 스킬: `/it-news-report` 또는 "오늘 IT 뉴스 보고서 만들어줘"
- 에이전트: "it-news-report 스킬 검토해줘"

### it-news-report

- 보고서는 `reports/it_news_YYYYMMDD.md`로 쓰고, `scripts/make_pdf.py`가 같은 이름의 PDF로 바꿉니다.
- PDF는 Chrome(또는 Edge) 헤드리스로 만듭니다. 파이썬 표준 라이브러리만 씁니다.
- 경로는 모두 프로젝트 최상위(`.claude` 폴더가 있는 곳) 기준입니다.
- PDF 이름은 보고서와 같고, 이미 있으면 덮어쓰지 않습니다. 리눅스에서는 한글 글꼴(`fonts-noto-cjk`)이 필요합니다.

### 텔레그램 전송 설정 (선택)

1. 텔레그램 `@BotFather`에서 `/newbot`으로 봇을 만들고 토큰을 받습니다.
2. 저장소 최상위에 `.env`를 만들고 `TELEGRAM_BOT_TOKEN=...`을 넣습니다.
3. 봇에게 아무 메시지나 보낸 뒤 `python3 .claude/skills/it-news-report/scripts/send_telegram.py --chat-id`로 나온 `TELEGRAM_CHAT_ID=...` 줄을 `.env`에 넣습니다.

`.env`와 `reports/`는 `.gitignore`에 들어 있어 올라가지 않습니다.
`.claude/` 폴더만 다른 프로젝트에 복사해 쓸 때는 그 프로젝트의 `.gitignore`에도 `.env`, `reports/`, `output/`, `send_log.txt`를 먼저 넣으세요.

### cardnew

`/cardnew 겨울철 난방비 줄이는 방법`처럼 입력합니다. 팩트체크가 끝나면 문구를 보여 주고, 확인을 받은 뒤 이미지를 만듭니다. 결과는 `output/날짜_주제/`에 저장됩니다. Chrome(또는 Edge)이 필요합니다.

**깃허브 이슈로 주문** (`.github/workflows/cardnews-order.yml`)

1. **Issues → New issue → 카드뉴스 주문**에 주제를 적습니다. 완성되면 이미지가 댓글로 달립니다.
2. 고치려면 그 이슈에 `/cardnew 표지를 질문으로 바꿔 줘`처럼 댓글을 답니다. 처음부터 새로 만듭니다.

저장소 소유자, 구성원, 협업자가 연 이슈만 처리합니다. 이미지는 `cardnews-output` 브랜치에 저장되며, 공개 저장소이므로 누구나 볼 수 있습니다. 비밀값은 아래 자동 검토와 같은 것을 씁니다.

## 자동 검토 (GitHub Actions)

`main`에 푸시할 때 `.claude/skills/` 또는 `.claude/agents/`가 바뀌었으면 `.github/workflows/skill-review.yml`이 실행됩니다.

1. 바뀐 스킬을 찾습니다. 에이전트만 바뀌었으면 모든 스킬이 대상입니다.
2. Claude Code CLI가 `skill-reviewer` 서브에이전트에게 검토를 맡깁니다. 파일 수정, 커밋, 외부 전송은 막혀 있습니다.
3. 검토 보고서를 해당 커밋의 댓글과 Actions 실행 요약에 남깁니다.

Actions 탭의 **Skill review → Run workflow**로 전체 스킬을 직접 검토할 수도 있습니다.

필요한 비밀값(Settings → Secrets and variables → Actions)은 둘 중 하나입니다.
- `CLAUDE_CODE_OAUTH_TOKEN`: Pro/Max 구독. 내 컴퓨터에서 `claude setup-token`으로 발급
- `ANTHROPIC_API_KEY`: API 키

## 이슈·PR에서 Claude 부르기

`.github/workflows/claude.yml`: 이슈나 PR 댓글에 `@claude`를 쓰면 Claude가 답합니다(쓰기 권한이 있는 사람의 댓글만). 저장소에 Claude GitHub 앱이 설치되어 있어야 합니다.
