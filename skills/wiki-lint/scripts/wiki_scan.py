#!/usr/bin/env python3
"""wiki_scan.py -- 위키의 기계적 점검을 한 번에 돈다. 판단이 필요한 항목(모순·낡은 주장 등)은 다루지 않는다.

    python wiki_scan.py                 # 점검 보고 (아무것도 고치지 않는다)
    python wiki_scan.py --sweep         # index.md 의 `## Sessions` 줄을 index-sessions.md 로 옮긴다
    python wiki_scan.py --vault /path/to/vault

점검: 깨진 링크 · 고아 페이지 · 카탈로그 누락/유령 항목 · index.md 에 남은 세션 줄 ·
      카탈로그 줄 길이 · 프론트매터 · superseded_by 대상과 인덱스 표시.
표준 라이브러리만 쓴다. 외부 서비스·LLM 호출 없음.
"""
import argparse
import glob
import os
import re
import sys
import unicodedata

INDEX = "wiki/index.md"
SESSIONS = "wiki/index-sessions.md"
LINE_CAP = 200                       # 카탈로그 한 줄 요약 글자 수 상한
TYPES = {"sources": "source", "entities": "entity", "concepts": "concept",
         "syntheses": "synthesis", "sessions": "session", "ideas": "idea"}
STATUSES = {"draft", "stable", "contested"}
STAGES = {"제안", "검토", "진행", "완료", "보류"}
SOURCES_OPTIONAL = {"session", "source"}
POINTER = ("세션 카탈로그는 [[index-sessions]]에 있다 (한 줄에 한 세션). **통째로 읽지 않는다** — "
           "`wiki-query`의 `wiki_find.py`나 grep으로 찾는다. 새 세션 줄은 그 파일 맨 아래에 붙인다.")
SESSIONS_HEAD = """---
type: index
updated: {today}
cap_since: {today}
---

# 세션 카탈로그

`wiki/sessions/`의 작업 기록 한 줄 요약. 날짜 오름차순, 새 줄은 맨 아래에 붙인다.
통째로 읽지 않는다 — `wiki_find.py`나 grep으로 찾는다. 요약은 {cap}자 이내, 자세한 내용은 페이지에 둔다.

"""


# ── 볼트 · 파일 ─────────────────────────────────────────────

def find_vault(arg=None):
    if arg:                            # 명시한 경로가 볼트가 아니면 다른 볼트로 넘어가지 않는다
        return os.path.abspath(arg) if os.path.isfile(os.path.join(arg, "wiki", "index.md")) else None
    cands = [os.environ.get("LLM_WIKI_VAULT")]
    cfg = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    pf = os.path.join(cfg, "llm-wiki", "vault-path")
    if os.path.isfile(pf):
        with open(pf, encoding="utf-8-sig") as f:
            cands.append(f.readline().strip())
    cands.append(os.getcwd())
    for c in cands:
        if c and os.path.isfile(os.path.join(c, "wiki", "index.md")):
            return os.path.abspath(c)
    return None


def nfc(s):
    """맥에서 만든 파일 이름은 자모가 풀린 꼴(NFD)일 수 있다 -- 링크·질문과 맞추려고 합친다."""
    return s if unicodedata.is_normalized("NFC", s) else unicodedata.normalize("NFC", s)


def read(path):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return nfc(f.read())


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def vpath(vault, rel):
    return os.path.join(vault, *rel.split("/"))


def split_frontmatter(text):
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    meta = {}
    for line in text[3:end].splitlines():
        m = re.match(r"^([A-Za-z_]+):\s*(.*)$", line)
        if m:
            meta[m.group(1)] = m.group(2).strip()
    nl = text.find("\n", end + 1)
    return meta, (text[nl + 1:] if nl >= 0 else "")


def strip_code(text):
    """펜스 코드블록과 인라인 코드를 걷어낸다 -- 예제 속 [[...]] 를 링크로 세지 않도록."""
    out, fence = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if not fence:
            out.append(re.sub(r"`[^`\n]*`", "", line))
    return "\n".join(out)


def links_in(text):
    """[[X]]·[[X|별칭]]·[[X#절]] → X 목록."""
    return [m.strip() for m in re.findall(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]", text or "") if m.strip()]


ENTRY = re.compile(r"^\s*[-*]\s+\[\[([^\]|#]+)[^\]]*\]\]")
ROW = re.compile(r"^\|\s*\[\[([^\]|#]+)[^\]]*\]\]\s*\|")

def parse_entries(lines):
    """목록 줄을 (이름, 한 줄로 이은 원문) 으로. 이어지는 들여쓴 줄은 앞 항목에 붙인다. 나머지 줄은 rest 로."""
    entries, rest, cur = [], [], None
    for line in lines:
        m = ENTRY.match(line)
        if m:
            cur = [m.group(1).strip(), line.strip()]
            entries.append(cur)
        elif cur and line[:1] in (" ", "\t") and line.strip():
            cur[1] += " " + line.strip()                # 들여쓴 이어진 줄
        else:
            cur = None
            rest.append(line)
    return [(n, t) for n, t in entries], rest


def catalog(vault):
    """{이름: (파일, 줄 원문)} 과 중복 목록. 목록 줄과 표 행을 모두 읽는다."""
    seen, dups = {}, []
    for rel in (INDEX, SESSIONS):
        p = vpath(vault, rel)
        if not os.path.isfile(p):
            continue
        lines = read(p).splitlines()
        ents, _ = parse_entries(lines)
        ents += [(m.group(1).strip(), l.strip()) for l in lines for m in [ROW.match(l)] if m]
        for name, text in ents:
            if name in seen:
                dups.append(name)
            else:
                seen[name] = (rel, text)
    return seen, dups


def sessions_section(lines):
    """index.md 줄 목록에서 `## Sessions` 절의 (시작, 끝) 줄 번호. 없으면 None."""
    start = next((i for i, l in enumerate(lines) if re.match(r"^##\s+Sessions\b", l)), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^##\s", lines[i])), len(lines))
    return start, end


# ── 점검 ────────────────────────────────────────────────────

def scan(vault):
    """{항목: [문자열]} -- 보고용."""
    rep = {k: [] for k in ("broken", "orphan", "uncataloged", "ghost", "dup", "stray",
                           "long", "frontmatter", "superseded")}
    pages = {}
    for p in sorted(glob.glob(os.path.join(vault, "wiki", "*", "*.md"))):
        name = nfc(os.path.splitext(os.path.basename(p))[0])
        meta, body = split_frontmatter(read(p))
        pages[name] = {"dir": os.path.basename(os.path.dirname(p)), "meta": meta,
                       "links": set(links_in(strip_code(body))) | set(links_in(meta.get("sources", "")))}

    known = set()                      # 볼트 안의 링크 대상 (md 는 확장자 없이, 그 외는 파일명 그대로)
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if d not in (".git", ".obsidian", ".trash", "node_modules")]
        for f in files:
            f = nfc(f)
            known.add(f[:-3] if f.endswith(".md") else f)

    cat, dups = catalog(vault)
    rep["dup"] = sorted(set(dups))
    rep["_long_old"] = 0
    sp = vpath(vault, SESSIONS)        # 상한을 들이기 전부터 있던 긴 줄(cap_since 이전 페이지)은 지적하지 않는다
    since = split_frontmatter(read(sp))[0].get("cap_since", "") if os.path.isfile(sp) else ""

    inbound = {}
    for name, pg in pages.items():
        for t in pg["links"]:
            t = t.split("/")[-1]
            inbound.setdefault(t, set()).add(name)
            if t not in known:
                rep["broken"].append(f"[[{t}]] ← {name}")

    for name, pg in pages.items():
        meta, kind = pg["meta"], TYPES.get(pg["dir"])
        if pg["dir"] != "sessions" and not (inbound.get(name, set()) - {name}):
            rep["orphan"].append(name)
        if name not in cat:
            rep["uncataloged"].append(f"{name} ({pg['dir']})")
        bad = []
        if not meta:
            bad.append("프론트매터 없음")
        else:
            if kind and meta.get("type") != kind:
                bad.append(f"type={meta.get('type') or '없음'} (폴더는 {kind})")
            for key in ("domain", "created", "updated"):
                if not meta.get(key):
                    bad.append(f"{key} 없음")
            if meta.get("status") not in STATUSES:
                bad.append(f"status={meta.get('status') or '없음'}")
            if "sources" not in meta or (meta.get("type") not in SOURCES_OPTIONAL and not links_in(meta["sources"])):
                bad.append("sources 비어 있음")
            if meta.get("type") == "idea":
                tg = links_in(meta.get("targets", ""))
                if not tg:
                    bad.append("targets 비어 있음")
                bad += [f"targets 대상 없음 [[{t}]]" for t in tg if t not in known]
                if meta.get("stage") not in STAGES:
                    bad.append(f"stage={meta.get('stage') or '없음'}")
        if bad:
            rep["frontmatter"].append(f"{name}: " + ", ".join(bad))
        sup = links_in(meta.get("superseded_by", ""))
        for t in sup:
            if t not in known:
                rep["superseded"].append(f"{name}: superseded_by 대상 없음 [[{t}]]")
        if sup and name in cat and "뒤집힘" not in cat[name][1]:
            rep["superseded"].append(f"{name}: 카탈로그 줄({cat[name][0]})에 `⤳ 뒤집힘:` 표시 없음")

    for name, (rel, text) in cat.items():
        if name not in pages and name not in known:
            rep["ghost"].append(f"[[{name}]] ({rel})")
        if len(text) > LINE_CAP + len(name) + 12:
            born = name[:10] if re.match(r"\d{4}-\d{2}-\d{2}", name) else pages.get(name, {}).get("meta", {}).get("created", "")
            if born >= since:
                rep["long"].append((name, len(text)))
            else:
                rep["_long_old"] += 1

    ip = vpath(vault, INDEX)
    lines = read(ip).splitlines()
    sec = sessions_section(lines)
    if sec:
        ents, _ = parse_entries(lines[sec[0] + 1:sec[1]])
        rep["stray"] = [n for n, _ in ents]
    rep["long"].sort(key=lambda r: (r[0][:1].isdigit(), r[0]), reverse=True)   # 날짜 붙은 최근 세션 먼저
    rep["_pages"] = len(pages)
    rep["_sessions"] = sum(1 for p in pages.values() if p["dir"] == "sessions")
    return rep


def report(rep, vault):
    out = [f"# 기계 점검 — {rep['_pages']}쪽 (세션 {rep['_sessions']}) · 볼트 {vault}"]

    def block(title, items, limit=40):
        if not items:
            return
        out.append(f"\n## {title} — {len(items)}건")
        out.extend(f"- {i}" for i in items[:limit])
        if len(items) > limit:
            out.append(f"- … 외 {len(items) - limit}건")

    block("깨진 링크 (대상 파일 없음)", sorted(set(rep["broken"])))
    block("고아 페이지 (유입 링크 없음, 세션 제외)", rep["orphan"])
    block("카탈로그에 없는 페이지", rep["uncataloged"])
    block("카탈로그에만 있고 파일이 없는 항목", rep["ghost"])
    block("카탈로그 중복 항목", rep["dup"])
    block("프론트매터", rep["frontmatter"])
    block("뒤집힘 표시", rep["superseded"])
    if rep["stray"]:
        out.append(f"\n## index.md `## Sessions` 에 남은 세션 줄 — {len(rep['stray'])}건")
        out.append("- `--sweep` 으로 index-sessions.md 로 옮긴다 (옛 버전 플러그인이 쓴 줄이거나 아직 분리 전).")
    if rep["long"]:
        out.append(f"\n## {LINE_CAP}자를 넘는 카탈로그 줄 — {len(rep['long'])}건")
        out.extend(f"- {n} ({c}자)" for n, c in rep["long"][:20])
        out.append("- 줄이는 건 판단이 든다: 넘치는 내용이 페이지 본문에 있는지 확인한 뒤 줄인다. 지우기만 하지 않는다.")
    if len(out) == 1:
        out.append("\n기계 점검 항목은 모두 깨끗하다.")
    if rep["_long_old"]:
        out.append(f"\n(길이 상한을 들이기 전부터 있던 긴 줄 {rep['_long_old']}건은 지적하지 않는다 — index-sessions.md 의 cap_since)")
    return "\n".join(out)


# ── 세션 줄 옮기기 ──────────────────────────────────────────

def sweep(vault, today):
    """index.md `## Sessions` 의 항목 줄을 index-sessions.md 로 옮긴다. 줄 내용은 그대로(이어진 줄만 한 줄로).
    여러 번 돌려도 같다. (옮긴 수, 이미 있어 건너뛴 이름 목록) 을 돌려준다."""
    ip, sp = vpath(vault, INDEX), vpath(vault, SESSIONS)
    lines = read(ip).splitlines()
    sec = sessions_section(lines)
    if not sec:
        return 0, []
    moved, rest = parse_entries(lines[sec[0] + 1:sec[1]])

    head, existing = SESSIONS_HEAD.format(today=today, cap=LINE_CAP), []
    if os.path.isfile(sp):
        old = read(sp).splitlines()
        existing, other = parse_entries(old)
        head = "\n".join(other).rstrip("\n") + "\n\n"
        head = re.sub(r"(?m)^updated:.*$", f"updated: {today}", head, count=1)
    have = {n for n, _ in existing}
    skipped = [n for n, _ in moved if n in have]
    fresh, seen = [], set(have)
    for n, t in moved:
        if n not in seen:
            seen.add(n)
            fresh.append((n, t))
    if not moved and os.path.isfile(sp):
        return 0, []
    merged = sorted(existing + fresh, key=lambda e: e[0])
    write(sp, head + "\n".join(t for _, t in merged) + "\n")

    keep = [l for l in rest if l.strip() and "[[index-sessions]]" not in l]
    section = [lines[sec[0]], "", POINTER, ""] + ([*keep, ""] if keep else [])
    new = lines[:sec[0]] + section + lines[sec[1]:]
    text = "\n".join(new).rstrip("\n") + "\n"
    text = re.sub(r"(?m)^updated:.*$", f"updated: {today}", text, count=1)
    write(ip, text)
    return len(fresh), skipped


def main(argv=None):
    ap = argparse.ArgumentParser(description="위키 기계 점검")
    ap.add_argument("--vault", help="볼트 절대경로 (없으면 환경변수·vault-path 파일·현재 디렉터리)")
    ap.add_argument("--sweep", action="store_true", help="index.md 의 세션 줄을 index-sessions.md 로 옮긴다")
    ap.add_argument("--today", help="updated 에 적을 날짜 (기본: 오늘)")
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    vault = find_vault(a.vault)
    if not vault:
        print("볼트를 찾지 못했다 (wiki/index.md 가 있어야 한다). --vault 경로를 확인하거나 wiki-init 으로 등록한다.", file=sys.stderr)
        return 2
    if a.sweep:
        import datetime
        n, skipped = sweep(vault, a.today or datetime.date.today().isoformat())
        print(f"세션 줄 {n}건을 {SESSIONS} 로 옮겼다." + (f" 이미 있어 건너뜀 {len(skipped)}건: " + ", ".join(skipped) if skipped else ""))
        return 0
    print(report(scan(vault), vault))
    return 0


if __name__ == "__main__":
    sys.exit(main())
