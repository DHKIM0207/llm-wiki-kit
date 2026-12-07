#!/usr/bin/env python3
"""wiki_find.py -- 질문에 맞는 위키 페이지를 본문 전체에서 찾아 순위를 매겨 짧게 보여 준다.

    python wiki_find.py "118 nginx reload 했는데 옛 설정이 돈다"
    python wiki_find.py -k 5 --type session "유튜브 업로드"
    python wiki_find.py --vault /path/to/vault "질문"

카탈로그(index.md · index-sessions.md)를 통째로 읽는 대신 이 출력(수천 자)만 컨텍스트에 싣는다.
표준 라이브러리만 쓴다. 외부 서비스·LLM 호출 없음. 색인 파일도 만들지 않는다(매번 전체를 읽어도 수백 ms).
"""
import argparse
import glob
import math
import os
import re
import sys
import unicodedata

CATALOGS = ("wiki/index.md", "wiki/index-sessions.md")
HUB_TYPES = ("entity", "concept", "synthesis")
W_TITLE, W_SUMMARY, W_BODY = 4.0, 2.5, 1.0
SUMMARY_SHOW = 170
SNIPPET_HALF = 55


# ── 볼트 · 파일 ─────────────────────────────────────────────

def find_vault(arg=None):
    """--vault → $LLM_WIKI_VAULT → <config>/llm-wiki/vault-path → 현재 디렉터리."""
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


def split_frontmatter(text):
    """(meta dict, body). meta 값은 원문 문자열 그대로 -- 완전한 YAML 해석은 하지 않는다."""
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


def links_in(value):
    return re.findall(r"\[\[([^\]|#]+)", value or "")


def catalog_entries(text):
    """카탈로그 본문 → {페이지 이름: 요약}. 목록 줄(이어지는 들여쓴 줄 포함)과 표 행을 읽는다."""
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^\s*[-*]\s+\[\[([^\]|#]+)[^\]]*\]\]\s*(?:[—–-]\s*)?(.*)$", line)
        if m:
            cur = m.group(1).strip()
            out.setdefault(cur, m.group(2).strip())
            continue
        t = re.match(r"^\|\s*\[\[([^\]|#]+)[^\]]*\]\]\s*\|(.*)$", line)
        if t:
            cur = None
            out.setdefault(t.group(1).strip(), " ".join(c.strip() for c in t.group(2).split("|") if c.strip()))
            continue
        if cur and line[:1] in (" ", "\t") and line.strip():
            out[cur] = (out[cur] + " " + line.strip()).strip()     # 들여쓴 이어진 줄
        else:
            cur = None
    return out


def load(vault):
    """[{name, path, type, summary, body, superseded, status, date}]"""
    cat = {}
    for rel in CATALOGS:
        p = os.path.join(vault, *rel.split("/"))
        if os.path.isfile(p):
            for k, v in catalog_entries(read(p)).items():
                cat.setdefault(k, v)
    docs = []
    for p in sorted(glob.glob(os.path.join(vault, "wiki", "*", "*.md"))):
        name = nfc(os.path.splitext(os.path.basename(p))[0])
        meta, body = split_frontmatter(read(p))
        summary = cat.get(name, "")
        if not summary:
            for para in re.split(r"\n\s*\n", body):
                para = para.strip()
                if para and not para.startswith(("#", ">", "|", "```", "---")):
                    summary = " ".join(para.split())
                    break
        d = re.match(r"^(\d{4}-\d{2}-\d{2})", name)
        docs.append({
            "name": name,
            "path": os.path.relpath(p, vault).replace("\\", "/"),
            "type": meta.get("type", ""),
            "summary": summary,
            "extra": " ".join([meta.get("tags", ""), meta.get("project", ""), meta.get("targets", "")]),
            "body": body,
            "superseded": links_in(meta.get("superseded_by")),
            "status": meta.get("status", ""),
            "date": d.group(1) if d else meta.get("updated", ""),
        })
    return docs


# ── 순위 ────────────────────────────────────────────────────

def tokenize(q):
    toks, seen = [], set()
    for t in re.findall(r"[0-9a-z][0-9a-z_.\-]*|[가-힣]+", q.lower()):
        t = t.strip("-._")
        if len(t) >= 2 and t not in seen:
            seen.add(t)
            toks.append(t)
    return toks


def variants(tok):
    """[(문자열, 할인)] -- 한글 낱말은 조사·어미를 떼어 낸 꼴도 본다. 영문 복합어는 조각도 본다."""
    out = [(tok, 1.0)]
    if re.fullmatch(r"[가-힣]+", tok):
        for cut in (1, 2):
            if len(tok) - cut >= 2:
                out.append((tok[:-cut], 0.75 ** cut))
    else:
        parts = [p for p in re.split(r"[-_.]", tok) if len(p) >= 2]
        if len(parts) > 1:
            out += [(p, 0.6) for p in parts]
    return out


def bigrams(tok):
    return [tok[i:i + 2] for i in range(len(tok) - 1)]


def rank(query, docs, types=None):
    """[(score, doc, best_term)] 점수 내림차순."""
    if types:
        docs = [d for d in docs if d["type"] in types]
    n = len(docs)
    toks = tokenize(query)
    if not n or not toks:
        return []
    low = [{
        "title": d["name"].lower().replace("-", " ") + " " + d["name"].lower(),
        "summary": (d["summary"] + " " + d["extra"]).lower(),
        "body": d["body"].lower(),
    } for d in docs]
    avg = sum(len(x["body"]) for x in low) / n or 1.0

    df_cache = {}

    def df(v):
        if v not in df_cache:
            df_cache[v] = sum(1 for x in low if v in x["title"] or v in x["summary"] or v in x["body"])
        return df_cache[v]

    plan = []          # 낱말마다 [(변형, 가중)]
    for t in toks:
        vs = [(v, w) for v, w in variants(t) if df(v) > 0]
        if not vs:     # 어느 꼴로도 안 나오면 두 글자 조각으로
            vs = [(b, 0.4) for b in dict.fromkeys(bigrams(t)) if df(b) > 0]
        plan.append(vs)

    dates = sorted({d["date"] for d in docs if d["date"]})
    pos = {dt: i / max(1, len(dates) - 1) for i, dt in enumerate(dates)}

    scored = []
    for d, x in zip(docs, low):
        total, hit, best, best_s = 0.0, 0, "", 0.0
        norm = 1.5 * (0.5 + 0.5 * len(x["body"]) / avg)
        for vs in plan:
            term = 0.0
            for v, w in vs:
                idf = math.log(1.0 + (n - df(v) + 0.5) / (df(v) + 0.5))
                ft, fs, fb = x["title"].count(v), x["summary"].count(v), x["body"].count(v)
                if not (ft or fs or fb):
                    continue
                s = w * idf * (W_TITLE * ft / (ft + 1.0) + W_SUMMARY * fs / (fs + 1.0) + W_BODY * fb / (fb + norm))
                if s > term:
                    term = s
                    if fb and s > best_s:
                        best, best_s = v, s
            if term:
                hit += 1
                total += term
        if not total:
            continue
        total *= 0.4 + 0.6 * hit / len(plan)                 # 낱말을 고루 맞힌 쪽을 올린다
        if d["type"] in HUB_TYPES:
            total *= 1.2                                      # 허브가 "지금 상태"를 대표한다
        if d["superseded"]:
            total *= 0.6                                      # 뒤집힌 페이지는 내린다(가리키는 쪽을 보라)
        total *= 1.0 + 0.08 * pos.get(d["date"], 0.0)         # 같은 주제면 늦은 기록 먼저
        scored.append([total, d, best])
    by_name = {r[1]["name"]: r for r in scored}
    for r in sorted(scored, key=lambda r: -r[0]):             # 뒤집은 쪽이 함께 걸렸으면 항상 그쪽을 위에
        for s in r[1]["superseded"]:
            if s in by_name and by_name[s][0] <= r[0]:
                by_name[s][0] = r[0] * 1.01
    scored.sort(key=lambda r: (-r[0], r[1]["name"]))
    return [tuple(r) for r in scored]


# ── 출력 ────────────────────────────────────────────────────

def clip(s, n):
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def snippet(doc, term):
    if not term or term in doc["summary"].lower()[:SUMMARY_SHOW]:
        return ""
    low = doc["body"].lower()
    i = low.find(term)
    while i >= 0 and low[low.rfind("\n", 0, i) + 1] == "#":
        i = low.find(term, i + 1)                      # 제목 줄은 건너뛴다 -- 요약과 겹친다
    if i < 0:
        return ""
    a, b = max(0, i - SNIPPET_HALF), min(len(doc["body"]), i + len(term) + SNIPPET_HALF)
    return ("…" if a else "") + " ".join(doc["body"][a:b].split()) + ("…" if b < len(doc["body"]) else "")


def render(query, vault, total, results, k):
    lines = [f"# \"{query}\" — {total}쪽 중 상위 {min(k, len(results))} · 볼트 {vault}"]
    if not results:
        lines.append("일치하는 페이지 없음. 낱말을 바꾸거나 `grep -ril \"낱말\" wiki/`로 확인한다.")
        return "\n".join(lines)
    for i, (_, d, term) in enumerate(results[:k], 1):
        head = f"{i}. {d['path']}"
        if d["type"]:
            head += f" · {d['type']}"
        if d["status"] == "contested":
            head += " · ⚠ contested(모순 상태)"
        lines.append(head)
        if d["superseded"]:
            lines.append("   ⚠ 뒤집힘 → " + ", ".join(f"[[{s}]]" for s in d["superseded"]) + " (그쪽이 현재 사실)")
        if d["summary"]:
            lines.append("   " + clip(d["summary"], SUMMARY_SHOW))
        sn = snippet(d, term)
        if sn:
            lines.append("   본문: " + sn)
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="위키 페이지 찾기 (본문 전체 검색, 순위)")
    ap.add_argument("query", nargs="+")
    ap.add_argument("-k", type=int, default=8, help="보여 줄 개수 (기본 8)")
    ap.add_argument("--type", action="append", help="session·entity·concept·synthesis·idea·source 로 좁히기 (여러 번 가능)")
    ap.add_argument("--newest", action="store_true", help="잘 맞는 쪽(상위 3k)을 늦은 날짜부터 보여 준다 -- 같은 주제의 가장 최근 기록 확인용")
    ap.add_argument("--vault", help="볼트 절대경로 (없으면 환경변수·vault-path 파일·현재 디렉터리)")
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
    docs = load(vault)
    q = nfc(" ".join(a.query))
    results = rank(q, docs, a.type)
    if a.newest:
        results = sorted(results[:a.k * 3], key=lambda r: r[1]["date"], reverse=True)
    print(render(q, vault, len(docs), results, a.k))
    return 0


if __name__ == "__main__":
    sys.exit(main())
