---
name: wiki-log
description: Use when a coding-agent work session in any project produced something worth remembering in the LLM wiki — a recurring problem solved, an environment quirk discovered, a design decision made, or a long debugging detour. Also use when the user says "위키에 남겨줘", "기록해줘", or approves a proposal to record the session.
---

# 작업 기록 → 위키

## 볼트 찾기

1. 세션 컨텍스트의 `LLM 위키 볼트:` 줄(플러그인 SessionStart 훅이 주입하거나 CLAUDE.md에 있음) → 그 절대경로
2. 없으면 `~/.claude/llm-wiki/vault-path` 파일 첫 줄
3. 없으면 현재 디렉터리가 볼트인지 — 루트에 `AGENTS.md`(또는 `CLAUDE.md`)와 `wiki/index.md`
4. 모두 아니면 멈추고 `wiki-init`을 권한다

이하 `<VAULT>`는 그 절대경로다. 이 스킬은 주로 볼트 밖에서 호출된다 — **모든 경로를 절대경로로 쓴다.**

## 핵심 원칙

**어느 프로젝트에서 작업했든 기록은 한 곳에 모인다.**

## 남길 가치가 있는가 — 먼저 판단한다

| 남긴다 | 남기지 않는다 |
|---|---|
| 되풀이될 문제를 해결했다 | 단순 조회, 일회성 명령 |
| 이 환경만의 특성을 발견했다 | 이미 코드·문서에 있는 것 |
| 설계 결정을 내렸다 | git 이력이 이미 기록하는 것 |
| 삽질이 길었다 | 결론 없이 끝난 탐색 |

애매하면 **택하지 않은 대안과 그 이유**가 있는지 본다. 있으면 남길 값어치가 있다.

## 절차

### 1. 기록 파일 작성

`<VAULT>/wiki/sessions/YYYY-MM-DD-<제목>.md`

제목은 한글 그대로, 공백은 하이픈. `domain` 허용값은 `<VAULT>/AGENTS.md`를 따른다.

```yaml
---
type: session
domain: work                   # 볼트 스키마의 도메인 중 하나
project: my-service            # 작업한 저장소·디렉터리 이름. 볼트 자체면 볼트 이름
created: YYYY-MM-DD
updated: YYYY-MM-DD
tags: [git, ssh]
sources: []                    # 참조한 위키 페이지가 있으면
status: stable
---
```

본문 네 부분. **셋째를 생략하지 않는다.**

```markdown
## 무엇을·왜
## 결과
## 알아낸 것        ← 이게 없으면 기록할 이유가 없다
## 후속 과제
```

"알아낸 것"에는 **재현 조건과 판별법**을 쓴다. "SSH가 안 됐다"가 아니라
"`git push` 출력에 `To https://`가 찍히면 전역 insteadOf가 SSH를 가로챈 것"처럼.

### 2. 세션 카탈로그에 한 줄 붙이기

`<VAULT>/wiki/index-sessions.md` **맨 아래에 붙인다. 파일을 읽지 않는다** — 수백 줄이고, 붙이는 데는 읽을 필요가 없다.

```bash
F="<VAULT>/wiki/index-sessions.md"
[ -n "$(tail -c 1 "$F")" ] && echo >> "$F"     # 마지막 줄이 줄바꿈 없이 끝났으면 먼저 줄을 바꾼다
cat >> "$F" <<'EOF'
- [[YYYY-MM-DD-GitHub-SSH-연동]] — insteadOf 규칙이 SSH를 HTTPS로 돌리는 함정
EOF
```

- **한 줄, `—` 뒤 요약은 200자 이내**(링크는 세지 않는다). 무엇을 했고 무엇이 핵심 함정인지만. 검색(`wiki_find.py`)이 본문 전체를 보므로
  판별법·수치·세부는 페이지의 "알아낸 것"에 두면 된다. 카탈로그 줄에 다시 옮겨 적지 않는다.
- `<<'EOF'`(따옴표 친 heredoc)는 `$`·백틱·백슬래시·따옴표를 글자 그대로 쓴다. 붙인 뒤 `tail -n 1`로 마지막 줄만 확인한다.
  셸에서 깨지면(heredoc을 못 쓰는 환경) `wc -l`로 줄 수를 보고 **마지막 두세 줄만** 읽어(offset) 편집 도구로 그 뒤에 붙인다.
- 파일이 없으면(0.2.0 이하에서 만든 볼트) `<VAULT>/wiki/index.md`의 `## Sessions` 절에 넣고,
  `wiki-lint`의 `wiki_scan.py --sweep`으로 카탈로그를 나누자고 제안한다.

### 3. log.md에 붙이기

`<VAULT>/wiki/log.md` 맨 아래에 붙인다. 이것도 **읽지 않고** 붙인다.

```bash
cat >> "<VAULT>/wiki/log.md" <<'EOF'

## [YYYY-MM-DD] session | <작업 제목>

<2~3줄 요약>
EOF
```

### 4. 관련 페이지 연결

기록에 등장한 개체·개념 페이지가 볼트에 이미 있으면 `[[링크]]`를 건다.
없는데 반복될 것 같으면 **만들지 말고 제안만 한다** — 세션 기록이 개체 페이지를
양산하면 위키가 지저분해진다.

### 5. 뒤집은 결정이 있으면 옛 페이지에 표시

이번 작업이 위키에 이미 적힌 결정·결론을 **바꿨는지** 확인한다 — 제거·전환·되돌림·교체·폐기,
또는 "예전 기록이 틀렸다"는 정정. 뒤집은 사실을 아는 때는 지금뿐이다. 점검(`wiki-lint`)까지
미루면 그사이 새 세션들이 옛 결정을 그대로 읽어 간다.

```bash
# 같은 주제의 옛 기록 찾기 — <SKILL_DIR>는 이 SKILL.md가 있는 디렉터리 (맥·리눅스는 python3)
python "<SKILL_DIR>/../wiki-query/scripts/wiki_find.py" --vault "<VAULT>" "바뀐 대상과 결정을 나타내는 낱말"
```

방금 쓴 이번 세션 페이지가 맨 위에 나오는 건 정상이다 — 그 아래의 옛 기록을 본다.

찾았으면 `<VAULT>/AGENTS.md`의 "뒤집힌 결정" 규칙대로:

- **핵심 결정이 뒤집힘** → 옛 페이지 프론트매터에 `superseded_by: ["[[이번-세션]]"]`(이미 있으면 배열에 추가),
  제목 아래 `> [!warning] 뒤집힘 (날짜) — <무엇이 무엇으로> → [[이번-세션]]`, `updated` 갱신.
  카탈로그의 그 줄 끝에 `⤳ 뒤집힘: [[이번-세션]]` — 줄은
  `grep -n "\[\[옛-페이지\]\]" "<VAULT>/wiki/index.md" "<VAULT>/wiki/index-sessions.md"`로 찾아 그 줄만 고친다.
- **일부 문장만** → 그 문장에 `~~취소선~~` + `(→ [[이번-세션]], 날짜: <새 내용>)`. `superseded_by`는 달지 않는다.
- 이번 세션 페이지 `sources`에 옛 페이지를 넣고 "알아낸 것"에 "[[옛 페이지]]의 ○○를 뒤집음 — 이유"를 적는다.
- 개체·개념 페이지가 옛 결정을 "현재 상태"로 서술하고 있으면 그 서술도 고친다.

옛 페이지의 나머지 본문은 고치지 않는다. 지우지 않는다.

### 6. 커밋 (볼트가 git 저장소일 때)

```bash
cd "<VAULT>" && git add wiki/ && git commit -m "session: <작업 제목>"
```

원격이 설정돼 있으면 `git push`까지. 볼트가 git 저장소가 아니면 이 단계를 건너뛴다.
푸시가 실패하면(오프라인 등) 보고만 하고 넘어간다. 로컬 커밋은 남는다.

## 흔한 실패

| 실패 | 결과 |
|---|---|
| "알아낸 것"을 비움 | 나중에 읽어도 쓸모없는 일지가 됨 |
| 무슨 일이 있었는지만 나열 | 재현 조건이 없어 다음에 못 씀 |
| 택하지 않은 대안을 안 씀 | 같은 대안을 또 검토하게 됨 |
| 카탈로그 줄 누락 | 한 줄 요약 없이 검색에 걸림 — `wiki-lint`가 "카탈로그에 없는 페이지"로 잡는다 |
| 카탈로그·`log.md`를 읽고 나서 붙임 | 기록 한 번에 수만 토큰. 붙이기는 `>>`로 충분하다 |
| 카탈로그 줄에 세부를 다 적음 | 줄이 수천 자로 불어나 카탈로그를 못 쓰게 됨. 세부는 페이지에 |
| 뒤집은 옛 페이지를 표시 안 함 | 새 세션이 폐기된 결정을 현재 사실로 읽음 |
| 뒤집혔다고 옛 페이지를 지우거나 덮어씀 | 왜 바꿨는지 경위가 사라짐 |
| 사소한 세션까지 기록 | 신호 대 잡음비 하락 |
| 상대경로 사용 | 볼트 밖에서 호출되므로 엉뚱한 곳에 씀 |
