"""Tavily advisory evidence tests — fully offline (injected search)."""

from proof.advisories import (
    advisories_to_markdown,
    advisories_to_prompt,
    extract_dep_changes,
    fetch_advisories,
)

PKG_DIFF = """diff --git a/package.json b/package.json
--- a/package.json
+++ b/package.json
@@ -10,7 +10,7 @@
   "dependencies": {
-    "express": "^4.17.21",
+    "express": "^4.19.2",
     "react": "^18.2.0",
+    "axios": "^1.6.8",
     "lodash": "^4.17.21"
   }
"""

REQ_DIFF = """diff --git a/requirements.txt b/requirements.txt
--- a/requirements.txt
+++ b/requirements.txt
@@ -1,3 +1,3 @@
-flask==2.0.1
+flask==3.0.2
 requests==2.31.0
"""


class TestExtract:
    def test_package_json_changes(self):
        changes = extract_dep_changes(PKG_DIFF)
        names = {c.name: c for c in changes}
        assert "express" in names
        assert names["express"].old == "^4.17.21"
        assert names["express"].new == "^4.19.2"
        assert "axios" in names          # newly added
        assert "react" not in names      # unchanged
        assert "lodash" not in names

    def test_requirements_changes(self):
        changes = extract_dep_changes(REQ_DIFF)
        assert len(changes) == 1
        assert changes[0].name == "flask"
        assert changes[0].new == "3.0.2"

    def test_no_dep_files(self):
        assert extract_dep_changes("diff --git a/src/a.py b/src/a.py\n+x = 1\n") == []


class TestFetch:
    def _search(self, query, key):
        if "express" in query:
            return [{
                "title": "CVE-2024-1234: express open redirect",
                "url": "https://nvd.nist.gov/CVE-2024-1234",
                "content": "A vulnerability in express …",
            }]
        return [{"title": "Blog post about react", "url": "https://x"}]

    def test_finds_security_hits_only(self):
        rep = fetch_advisories(PKG_DIFF, "tvly-key", search_fn=self._search)
        assert rep.ok
        assert any(f.package == "express" for f in rep.findings)
        # blog post about react filtered out by security keyword gate
        assert all("blog" not in f.title.lower() for f in rep.findings)
        assert "express" in " ".join(rep.deps_checked)

    def test_no_key_skips(self):
        rep = fetch_advisories(PKG_DIFF, "")
        assert not rep.ok
        assert "TAVILY" in rep.skipped_reason

    def test_no_changes_skips(self):
        rep = fetch_advisories("diff --git a/a.py b/a.py\n+x\n", "key")
        assert not rep.ok
        assert "no dependency" in rep.skipped_reason

    def test_search_failure_is_soft(self):
        def boom(q, k):
            raise RuntimeError("network down")
        rep = fetch_advisories(PKG_DIFF, "key", search_fn=boom)
        assert not rep.ok
        assert "failed" in rep.skipped_reason


class TestRender:
    def test_prompt_section_with_findings(self):
        rep = fetch_advisories(PKG_DIFF, "k", search_fn=lambda q, k: [{
            "title": "CVE-2024-1 xss in express",
            "url": "https://nvd.example", "content": "…"}])
        text = advisories_to_prompt(rep)
        assert "Tavily" in text
        assert "CVE-2024-1" in text

    def test_prompt_section_skipped(self):
        assert "skipped" in advisories_to_prompt(
            fetch_advisories(PKG_DIFF, ""))

    def test_markdown_only_when_findings(self):
        empty = fetch_advisories("diff --git a/a.py b/a.py\n+x\n", "k")
        assert advisories_to_markdown(empty) == ""
        rep = fetch_advisories(PKG_DIFF, "k", search_fn=lambda q, k: [{
            "title": "CVE-2024-9 rce", "url": "https://c", "content": ""}])
        md = advisories_to_markdown(rep)
        assert "🔒" in md and "CVE-2024-9" in md

    def test_prompt_includes_advisories_section(self):
        from proof.capture import CaptureReport
        from proof.review import build_prompt
        from proof.repo import DiffInfo
        d = DiffInfo(patch="diff", files=[])
        p = build_prompt("t", "", d, "", True, CaptureReport(skipped_reason="x"),
                         advisories_text="## Dependency advisories\n- express CVE")
        assert "Dependency advisories" in p


class TestExtractEndpoint:
    """Tavily Extract deepens Search hits — best-effort, never destructive."""

    def _search(self, query, key):
        if "express" in query:
            return [{
                "title": "CVE-2024-1234: express open redirect",
                "url": "https://nvd.nist.gov/CVE-2024-1234",
                "content": "snippet…",
            }]
        return []

    def test_extract_deepens_top_hits(self):
        seen = {}

        def fake_extract(urls, key):
            seen["urls"] = list(urls)
            return {u: f"FULL CONTENT for {u}" for u in urls}

        rep = fetch_advisories(PKG_DIFF, "k", search_fn=self._search,
                               extract_fn=fake_extract)
        assert rep.extracted_pages >= 1
        assert seen["urls"] and len(seen["urls"]) <= 2  # MAX_EXTRACT_URLS cap
        deepened = next(f for f in rep.findings if f.extracted)
        assert "FULL CONTENT" in deepened.extracted
        prompt = advisories_to_prompt(rep)
        assert "Search + Extract" in prompt
        assert "extracted:" in prompt
        assert "Search + Extract" in advisories_to_markdown(rep)

    def test_extract_failure_keeps_search_evidence(self):
        def boom(urls, key):
            raise RuntimeError("rate limited")

        rep = fetch_advisories(PKG_DIFF, "k", search_fn=self._search,
                               extract_fn=boom)
        assert rep.findings                      # search evidence stands
        assert rep.extracted_pages == 0
        assert "Extract failed" in rep.extract_note
        assert "Extract failed" in advisories_to_prompt(rep)

    def test_search_stubbed_means_no_extract_network(self):
        # Injecting search_fn stubs the network — no silent HTTP in tests.
        rep = fetch_advisories(PKG_DIFF, "k", search_fn=self._search)
        assert rep.extracted_pages == 0
        assert rep.extract_note == ""
        assert "via Tavily Search)" in advisories_to_prompt(rep)
