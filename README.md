# llm-wiki — LLM이 관리하는 지식 위키

AI 코딩 에이전트(Claude Code, Codex)가 Obsidian 볼트를 **직접 쓰고 관리하는** 개인 지식 위키용 플러그인.
공개된 "LLM Wiki" 패턴 아이디어 문서를 실제 업무에 몇 달 써보며 다듬은 절차다.

<p align="center">
  <a href="docs/media/llm-wiki-intro.mp4"><img src="docs/media/llm-wiki-intro-loop.gif" width="420" alt="LLM 위키 동작 — 작업 전 위키를 먼저 찾아보고, 끝나면 기록을 제안한다"></a>
  <br>
  <a href="docs/media/llm-wiki-intro.mp4">▶ 45초 소개 영상 보기 (MP4, 한국어 자막)</a>
</p>

## 왜 RAG가 아니라 위키인가

파일을 올려두고 질문할 때마다 검색하는 방식(RAG)은 매번 지식을 처음부터 다시 짜맞춘다. 쌓이는 게 없다.
이 방식은 **자료를 넣을 때** LLM이 읽고 기존 페이지들에 통합해 둔다. 개체·개념 페이지가 자료를 거듭할수록
두꺼워지고, 모순은 표시되고, 좋은 답변은 다시 위키로 돌아간다. 사람은 자료를 모으고 질문만 한다.

| 역할 | 누가 |
|---|---|
| 자료 수집, 방향 잡기, 질문 | 사람 |
| 요약·상호참조·분류·모순 표시·기록 관리 | LLM |
| 읽기·탐색 (그래프 뷰, 백링크) | Obsidian |

## 들어 있는 것

| 스킬 | 언제 |
|---|---|
| `wiki-init` | 새 볼트 만들기 / 기존 볼트 경로 등록 |
| `wiki-ingest` | `raw/`에 넣은 자료를 위키에 통합 ("이거 위키에 넣어줘") |
| `wiki-query` | 위키에 질문 — 볼트 안·밖 어디서든. 작업 시작 전 능동 참조도 이것 |
| `wiki-lint` | 모순·뒤집힌 결정 미표시·고아 페이지·깨진 링크·낡은 아이디어 점검 |
| `wiki-log` | 다른 프로젝트에서 한 작업(삽질·설계 결정·환경 함정)을 위키에 기록 |

| 훅 | 하는 일 |
|---|---|
| SessionStart | 매 세션 볼트 경로 + **"작업 전 위키 먼저 참조 · 작업 후 기록 먼저 제안"** 규칙을 컨텍스트에 주입 (`hooks/wiki-rules.md`) |
| PreCompact | 컨텍스트 압축 직전에 "위키에 남길 작업이 있으면 기록을 제안하라"고 상기 — 긴 세션에서 제안을 놓치지 않게 |

그래서 전역 CLAUDE.md를 따로 고치지 않아도, 설치 + `wiki-init`만 하면 Claude가 알아서 묻고 찾아본다.

플러그인으로 설치하면 이름에 접두사가 붙는다 — `/llm-wiki:wiki-query` 식. 평소엔 "위키에 넣어줘"처럼
말로 요청하면 알아서 고른다.

`skills/wiki-init/template/`에 새 볼트 뼈대(스키마 `AGENTS.md`, `index.md`, `index-sessions.md`, `log.md`, 폴더, `.gitignore`)가 있다.

## 설치 (Claude Code)

> 한 장짜리 설치 안내: [docs/설치안내.pdf](docs/설치안내.pdf) (원본 `docs/설치안내.html` — 고친 뒤 Edge/Chrome에서 PDF로 인쇄)

Claude Code 대화창에서:

```
/plugin marketplace add DHKIM0207/llm-wiki-kit
/plugin install llm-wiki@llm-wiki-kit
```

그 다음 새 세션에서:

```
LLM 위키 만들어줘
```

→ `wiki-init`이 볼트 위치·이름·도메인을 묻고, 뼈대를 깔고, 경로를 `~/.claude/llm-wiki/vault-path`에
등록한다. **다음 세션부터**(또는 `/clear` 후) 훅이 규칙을 넣기 시작한다.

### 업데이트 (Claude Code)

이 저장소 같은 서드파티 마켓플레이스는 **자동 업데이트가 기본으로 꺼져 있다.** 새 버전이 나와도 저절로 받지 않는다.

- **자동 업데이트 켜기 (권장)**: `/plugin` → Marketplaces → `llm-wiki-kit` → **Enable auto-update**.
  켜 두면 세션 중 새 버전을 받아 두고 다음 실행부터 적용된다(바로 쓰려면 `/reload-plugins`).
- **수동 업데이트**: 터미널에서 두 줄. 첫 줄만으로는 목록만 새로고침되고 설치본은 그대로다.

  ```bash
  claude plugin marketplace update llm-wiki-kit
  claude plugin update llm-wiki@llm-wiki-kit
  ```

  대화창에서는 `/plugin`의 Installed 탭에서 `llm-wiki`를 골라 업데이트해도 된다. 적용은 재시작(또는 `/reload-plugins`) 후.

버전은 `plugin.json`의 `version`으로 판단한다. 만드는 쪽은 버전을 올려야 사용자에게 업데이트가 간다.

### 플러그인 없이 수동 설치

`skills/` 아래 다섯 폴더를 `~/.claude/skills/`에 복사하고, 훅 대신 `hooks/wiki-rules.md`의
내용을 `{{VAULT_PATH}}`만 바꿔 `~/.claude/CLAUDE.md` 끝에 붙인다. (PreCompact 상기는 빠진다.)

### Codex

Codex CLI(0.162 기준)는 Claude Code 마켓플레이스 형식을 그대로 읽는다. 터미널에서:

```bash
codex plugin marketplace add DHKIM0207/llm-wiki-kit
codex plugin add llm-wiki@llm-wiki-kit
codex plugin list        # llm-wiki@llm-wiki-kit  installed, enabled 확인
```

새 Codex 세션에서 `LLM 위키 만들어줘` → `wiki-init`. 스킬은 `llm-wiki:wiki-query` 식 이름으로 잡힌다.

플러그인 훅(먼저 참조·먼저 제안 규칙 주입)이 Codex에서 도는지는 아직 검증하지 않았다.
그래서 `wiki-init`이 Codex 사용자에게 `hooks/wiki-rules.md`(볼트 경로 치환)를 `~/.codex/AGENTS.md`에
붙일지 묻는다 — 붙이면 훅 없이도 규칙이 적용된다.
볼트 스키마가 `AGENTS.md`이고 `CLAUDE.md`는 이를 `@AGENTS.md`로 import만 하므로 두 에이전트가 같은 규칙을 읽는다.

업데이트: `codex plugin marketplace upgrade llm-wiki-kit` 후 `codex plugin add llm-wiki@llm-wiki-kit`.

## 설정은 파일 한 줄

`~/.claude/llm-wiki/vault-path` 에 볼트 절대경로 한 줄. `wiki-init`이 쓴다.
환경변수 `LLM_WIKI_VAULT`가 있으면 그게 우선한다. 볼트를 옮기면 이 파일만 고치면 된다.

파일이 없으면 훅은 규칙을 넣지 않고 "볼트 미설정" 안내만 한다 — 설치만 해두고 안 쓰는 사람에게는 조용하다.

## 볼트 구조

```
raw/            원본 자료 — 사람 소유, LLM은 읽기만. git 제외
wiki/sources/   자료 하나당 요약
wiki/entities/  사람·조직·장비·시스템·제품
wiki/concepts/  기술·개념·방법론
wiki/syntheses/ 여러 자료를 종합한 결론
wiki/sessions/  코딩 에이전트 작업 기록
wiki/ideas/     앞으로 개발·개선할 것
wiki/index.md           허브 카탈로그 — 짧다
wiki/index-sessions.md  세션 카탈로그 — 길어지므로 통째로 읽지 않고 찾는다
wiki/log.md             시간순 기록 (append-only)
AGENTS.md       스키마: 페이지 형식·불변 규칙 (함께 고쳐 나간다)
```

폴더를 도메인(업무/개인/연구)이 아니라 **유형**으로 나누고 도메인은 프론트매터로만 표시한다.
그래야 업무에서 만난 장비가 연구 과제의 근거로 이어지는 식의 연결이 생긴다.

## 설계상 핵심 규칙

- **자료 하나가 10~15개 페이지를 건드린다.** 요약 하나 던져두는 건 위키가 아니라 요약 폴더다.
- **수집 전에 요점 3~5개를 사람과 먼저 맞춘다.** 방향이 어긋나면 이후 페이지가 전부 어긋난다.
- **모순은 덮어쓰지 않는다.** 양쪽에 `status: contested`를 달고 사람이 판정한다.
- **뒤집힌 결정은 지우지 않고 표시한다.** 나중에 바꾼 결정은 옛 페이지에 `superseded_by` + 경고를 달고, 인덱스 줄에 `⤳ 뒤집힘:`을 붙인다.
  질의는 그 표시를 따라가 최신 기록으로 답한다. 위키가 쌓일수록 폐기된 결정이 새 세션에 섞여 드는 것을 막는다.
- **근거 없는 문장을 쓰지 않는다.** 모든 페이지에 `sources`.
- **좋은 답변은 `syntheses/`로 되돌린다.** 채팅에만 남기면 사라진다.
- **점검은 보고서다.** 기계적으로 명백한 것만 고치고 판단은 사람에게 묻는다. 삭제하지 않는다.

## 권장 환경

- Obsidian + `obsidian-git`(자동 커밋·동기화) + `dataview`(프론트매터 질의)
- 셸 예제는 bash 기준 — Windows는 Git Bash
- 검색 엔진은 필요 없다. 찾기·점검 스크립트가 Python 3 표준 라이브러리만으로 돈다(아래 "커진 위키").

## 커진 위키 (0.3.0)

세션이 수백 개 쌓이면 `index.md`가 수십만 자가 되어, "인덱스 먼저 읽기"가 질문 하나에 십만 토큰을 쓴다.
0.3.0은 카탈로그를 통째로 읽지 않게 바꿨다.

| 스크립트 | 하는 일 |
|---|---|
| `skills/wiki-query/scripts/wiki_find.py "질문"` | 본문 전체에서 찾아 상위 8쪽을 경로·한 줄 요약·뒤집힘 표시와 함께 출력 (2천 자 안팎) |
| `skills/wiki-lint/scripts/wiki_scan.py` | 깨진 링크·고아·카탈로그 누락·프론트매터·뒤집힘 표시를 한 번에 점검 (1초 이내) |
| `skills/wiki-lint/scripts/wiki_scan.py --sweep` | `index.md`의 세션 줄을 `index-sessions.md`로 옮긴다 |

- 세션 줄은 `wiki/index-sessions.md`에 한 줄(요약 200자 이내)씩, 읽지 않고 맨 아래에 붙인다. `log.md`도 같다.
- **0.2.0 이하에서 만든 볼트**는 `wiki-lint`를 한 번 돌리면 `--sweep`으로 나눈다. 줄 내용은 그대로 옮긴다.
  아직 옛 버전을 쓰는 기기가 `index.md`의 `## Sessions`에 줄을 붙여도 검색에는 걸리고, 다음 점검이 옮긴다.
- 외부 서비스·LLM 호출·색인 파일이 없다. 테스트: `python -m unittest discover -s tests`

300세션(본문 158만 자) 볼트에서 잰 값: `index.md` 통째 읽기 119,717토큰 → `wiki_find.py` 출력 평균 2,256자,
직접 만든 질문 25개 모두 상위 8 안(인덱스 grep은 21개). 기계 점검은 bash 루프 57초 → 0.3초.
찾은 뒤 페이지를 읽는 비용은 그대로다.

## 하지 않는 것

- 임베딩 기반 RAG 인프라
- 모든 세션 자동 기록(Stop 훅) — 사소한 세션까지 쌓여 위키가 지저분해진다. 훅은 **상기만** 하고, 기록은 LLM이 제안해 사람이 승인한다.

## 알려진 한계

- 먼저 참조·먼저 제안은 규칙을 **따르는 경향**이지 보장이 아니다. 가끔 빠뜨린다.
- 훅 스크립트는 bash로 돈다 — Windows는 Git Bash가 필요하다(Claude Code 설치 요건과 같다).
- 이미 전역 CLAUDE.md에 비슷한 위키 규칙을 둔 사람은 훅과 중복되니 한쪽을 지운다.
