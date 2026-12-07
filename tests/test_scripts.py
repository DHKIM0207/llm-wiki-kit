"""wiki_find.py · wiki_scan.py 테스트. 표준 라이브러리만: python -m unittest discover -s tests"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "skills", "wiki-query", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "skills", "wiki-lint", "scripts"))
import wiki_find as wf   # noqa: E402
import wiki_scan as ws   # noqa: E402

FM = ("---\ntype: {type}\ndomain: work\ncreated: 2026-01-01\nupdated: 2026-01-01\n"
      "tags: [{tags}]\nsources: {sources}\nstatus: stable\n{extra}---\n\n")


def page(vault, folder, name, body, type_, tags="", sources="[]", extra=""):
    d = os.path.join(vault, "wiki", folder)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name + ".md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(FM.format(type=type_, tags=tags, sources=sources, extra=extra) + body)


def make_vault(tmp):
    os.makedirs(os.path.join(tmp, "wiki"))
    page(tmp, "concepts", "nginx-단일파일-마운트", "# nginx\n\n파일 단위 bind mount 라서 sed -i 로 고치면 옛 설정이 돈다.\n",
         "concept", sources='["[[2026-01-02-nginx-reload-함정]]"]')
    page(tmp, "sessions", "2026-01-02-nginx-reload-함정",
         "## 알아낸 것\n\nreload 는 성공하는데 inode 가 바뀌어 컨테이너는 옛 파일을 본다. [[nginx-단일파일-마운트]] 참고.\n", "session")
    page(tmp, "sessions", "2026-01-03-캐시를-Redis로",
         "## 결과\n\n세션 캐시를 Redis 에 두기로 했다.\n", "session",
         extra='superseded_by: ["[[2026-02-01-Redis-제거]]"]\n')
    page(tmp, "sessions", "2026-02-01-Redis-제거",
         "## 결과\n\nRedis 를 운영에서 제거하고 캐시는 메모리로 옮겼다. `[[예제-링크]]` 는 코드다.\n", "session",
         sources='["[[2026-01-03-캐시를-Redis로]]"]')
    page(tmp, "sessions", "2026-02-02-유튜브-업로드", "## 결과\n\n영상을 올렸다. [[없는-페이지]] 를 본다.\n", "session")
    page(tmp, "ideas", "배포-자동화", "## 현재 상태\n\n수동 배포.\n", "idea",
         sources='["[[nginx-단일파일-마운트]]"]', extra='targets: ["[[없는-시스템]]"]\nstage: 제안\npriority: high\n')
    with open(os.path.join(tmp, "wiki", "index.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("---\ntype: index\nupdated: 2026-01-01\n---\n\n# 인덱스\n\n## Concepts — 개념\n\n"
                "- [[nginx-단일파일-마운트]] — 파일 단위 마운트 함정\n\n"
                "## Sessions — 작업 기록\n"
                "- [[2026-02-01-Redis-제거]] — Redis 를 운영에서 제거\n"
                "- [[2026-01-03-캐시를-Redis로]] — 세션 캐시를 Redis 로\n"
                "  이어지는 줄 ⤳ 뒤집힘: [[2026-02-01-Redis-제거]]\n"
                "- [[2026-01-02-nginx-reload-함정]] — reload 성공해도 옛 설정\n\n"
                "## Ideas — 개발·개선할 것\n\n| 항목 | 대상 |\n|---|---|\n| [[배포-자동화]] | [[없는-시스템]] |\n")
    return tmp


class FindTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = make_vault(self.tmp.name)
        self.docs = wf.load(self.vault)

    def tearDown(self):
        self.tmp.cleanup()

    def names(self, q, **kw):
        return [d["name"] for _, d, _ in wf.rank(q, self.docs, **kw)]

    def test_particles_are_stripped(self):
        self.assertEqual(self.names("설정이 계속 돈다 nginx에서")[0], "nginx-단일파일-마운트")

    def test_body_only_word_is_found(self):
        self.assertIn("2026-01-02-nginx-reload-함정", self.names("inode"))

    def test_superseded_page_ranks_below_its_successor(self):
        got = self.names("Redis 캐시")
        self.assertLess(got.index("2026-02-01-Redis-제거"), got.index("2026-01-03-캐시를-Redis로"))

    def test_render_marks_superseded(self):
        out = wf.render("Redis", self.vault, len(self.docs), wf.rank("Redis 캐시", self.docs), 8)
        self.assertIn("⚠ 뒤집힘 → [[2026-02-01-Redis-제거]]", out)

    def test_type_filter(self):
        self.assertEqual(self.names("nginx", types=["session"]), ["2026-01-02-nginx-reload-함정"])

    def test_no_match(self):
        self.assertEqual(self.names("zzzqqq"), [])
        self.assertIn("일치하는 페이지 없음", wf.render("zzzqqq", self.vault, 6, [], 8))

    def test_catalog_summary_joins_continuation_and_reads_table(self):
        s = {d["name"]: d["summary"] for d in self.docs}
        self.assertIn("이어지는 줄", s["2026-01-03-캐시를-Redis로"])
        self.assertIn("없는-시스템", s["배포-자동화"])

    def test_uncataloged_page_gets_body_summary(self):
        s = {d["name"]: d["summary"] for d in self.docs}
        self.assertTrue(s["2026-02-02-유튜브-업로드"].startswith("영상을 올렸다"))


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = make_vault(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_report(self):
        rep = ws.scan(self.vault)
        self.assertEqual(rep["broken"], ["[[없는-페이지]] ← 2026-02-02-유튜브-업로드"])   # 인라인 코드 속 링크는 세지 않는다
        self.assertEqual(rep["orphan"], ["배포-자동화"])
        self.assertEqual(rep["uncataloged"], ["2026-02-02-유튜브-업로드 (sessions)"])
        self.assertEqual(len(rep["stray"]), 3)
        self.assertTrue(any("targets 대상 없음 [[없는-시스템]]" in x for x in rep["frontmatter"]))
        self.assertEqual(rep["superseded"], [])                                          # 이어진 줄의 표시도 읽는다

    def test_missing_superseded_marker(self):
        ip = os.path.join(self.vault, "wiki", "index.md")
        ws.write(ip, ws.read(ip).replace("  이어지는 줄 ⤳ 뒤집힘: [[2026-02-01-Redis-제거]]\n", ""))
        self.assertEqual(len(ws.scan(self.vault)["superseded"]), 1)

    def test_sweep_moves_lines_and_is_idempotent(self):
        n, skipped = ws.sweep(self.vault, "2026-03-01")
        self.assertEqual((n, skipped), (3, []))
        cat = ws.read(os.path.join(self.vault, "wiki", "index-sessions.md"))
        entries = [l for l in cat.splitlines() if l.startswith("- [[")]
        self.assertEqual([l.split("]]")[0][4:] for l in entries],
                         ["2026-01-02-nginx-reload-함정", "2026-01-03-캐시를-Redis로", "2026-02-01-Redis-제거"])
        self.assertIn("세션 캐시를 Redis 로 이어지는 줄 ⤳ 뒤집힘: [[2026-02-01-Redis-제거]]", cat)
        idx = ws.read(os.path.join(self.vault, "wiki", "index.md"))
        self.assertIn("[[index-sessions]]", idx)
        self.assertNotIn("- [[2026-02-01-Redis-제거]]", idx)
        self.assertIn("## Ideas — 개발·개선할 것", idx)
        self.assertIn("updated: 2026-03-01", idx)
        self.assertEqual(ws.sweep(self.vault, "2026-03-01"), (0, []))
        self.assertEqual(idx, ws.read(os.path.join(self.vault, "wiki", "index.md")))
        self.assertEqual(cat, ws.read(os.path.join(self.vault, "wiki", "index-sessions.md")))
        rep = ws.scan(self.vault)
        self.assertEqual(rep["stray"], [])
        self.assertEqual(rep["broken"], ["[[없는-페이지]] ← 2026-02-02-유튜브-업로드"])

    def test_sweep_collects_strays_appended_by_old_plugin(self):
        ws.sweep(self.vault, "2026-03-01")
        ip = os.path.join(self.vault, "wiki", "index.md")
        ws.write(ip, ws.read(ip).replace(
            "## Sessions — 작업 기록\n",
            "## Sessions — 작업 기록\n- [[2026-02-02-유튜브-업로드]] — 영상 올림\n- [[2026-02-01-Redis-제거]] — 중복\n"))
        n, skipped = ws.sweep(self.vault, "2026-03-02")
        self.assertEqual((n, skipped), (1, ["2026-02-01-Redis-제거"]))
        cat = ws.read(os.path.join(self.vault, "wiki", "index-sessions.md"))
        self.assertEqual(cat.count("[[2026-02-01-Redis-제거]] —"), 1)
        self.assertTrue(cat.rstrip().endswith("- [[2026-02-02-유튜브-업로드]] — 영상 올림"))
        self.assertEqual(ws.read(ip).count("[[index-sessions]]"), 1)
        self.assertEqual(ws.scan(self.vault)["uncataloged"], [])

    def test_explicit_vault_that_is_not_a_vault_never_falls_back(self):
        bad = os.path.join(self.vault, "no-such-dir")
        os.environ["LLM_WIKI_VAULT"] = self.vault          # 넘어갈 곳이 있어도 넘어가지 않는다
        try:
            self.assertIsNone(ws.find_vault(bad))
            self.assertIsNone(wf.find_vault(bad))
            self.assertEqual(ws.main(["--vault", bad, "--sweep"]), 2)
            self.assertEqual(wf.main(["--vault", bad, "nginx"]), 2)
            self.assertEqual(ws.find_vault(None), os.path.abspath(self.vault))
        finally:
            del os.environ["LLM_WIKI_VAULT"]
        self.assertFalse(os.path.exists(os.path.join(self.vault, "wiki", "index-sessions.md")))

    def test_line_cap_spares_lines_older_than_cap_since(self):
        ip = os.path.join(self.vault, "wiki", "index.md")
        ws.write(ip, ws.read(ip).replace("Redis 를 운영에서 제거\n", "Redis 를 운영에서 제거 " + "가" * 300 + "\n")
                                 .replace("reload 성공해도 옛 설정\n", "reload 성공해도 옛 설정 " + "나" * 300 + "\n"))
        self.assertEqual(len(ws.scan(self.vault)["long"]), 2)             # cap_since 가 없으면 전부 본다
        ws.sweep(self.vault, "2026-02-01")                                # 새 카탈로그의 cap_since = 2026-02-01
        rep = ws.scan(self.vault)
        self.assertEqual([n for n, _ in rep["long"]], ["2026-02-01-Redis-제거"])
        self.assertEqual(rep["_long_old"], 1)

    def test_find_reads_both_catalogs_after_sweep(self):
        ws.sweep(self.vault, "2026-03-01")
        s = {d["name"]: d["summary"] for d in wf.load(self.vault)}
        self.assertIn("reload 성공해도 옛 설정", s["2026-01-02-nginx-reload-함정"])


if __name__ == "__main__":
    unittest.main()
