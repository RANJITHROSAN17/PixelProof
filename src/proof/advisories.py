"""Dependency advisory evidence via Tavily (Best Use of Tavily track).

When a PR changes dependencies, Proof extracts the affected packages from
the unified diff and searches Tavily (**Search endpoint**) for CVEs /
advisories on the *new* versions. The strongest hits are then deepened
with the Tavily **Extract endpoint** — the actual advisory page content
becomes citable evidence instead of a search snippet. Findings become a
fourth evidence type in the review packet — the model can cite them, and
they render in the markdown as a "Dependency advisories" section with
sources.

Endpoints used: Search (find) + Extract (read) — both best-effort: an
Extract failure never discards Search evidence.

Graceful degradation (Parth: failures are evidence, not crashes):
  * no TAVILY_API_KEY      → step skipped, review proceeds
  * no dependency changes  → step skipped (most PRs)
  * Tavily unreachable     → skipped with a warning in the run log
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

import httpx

TAVILY_ENDPOINT = "https://api.tavily.com/search"
TAVILY_EXTRACT_ENDPOINT = "https://api.tavily.com/extract"

# Hard cap: keep a review cheap even on dependency-heavy PRs.
MAX_QUERIES = 4
MAX_RESULTS_PER_QUERY = 3
MAX_EXTRACT_URLS = 2  # Extract costs more per call — deepen only the top hits

# Ecosystem filename detection
_PKG_FILES = ("package.json", "package-lock.json", "yarn.lock",
              "requirements.txt", "pyproject.toml", "poetry.lock",
              "Pipfile", "go.mod", "Gemfile.lock", "Cargo.toml")


@dataclass
class DepChange:
    name: str
    old: str = ""
    new: str = ""
    ecosystem: str = ""
    file: str = ""


@dataclass
class Finding:
    package: str
    version: str
    title: str
    url: str
    snippet: str = ""
    extracted: str = ""  # Tavily Extract page content (best-effort)

    def to_dict(self) -> dict[str, Any]:
        return {
            "package": self.package, "version": self.version,
            "title": self.title, "url": self.url, "snippet": self.snippet,
            "extracted": self.extracted,
        }


@dataclass
class AdvisoryReport:
    findings: list[Finding] = field(default_factory=list)
    deps_checked: list[str] = field(default_factory=list)
    skipped_reason: str = ""
    extracted_pages: int = 0   # how many findings got the Extract treatment
    extract_note: str = ""     # honest note when Extract could not run

    @property
    def ok(self) -> bool:
        return not self.skipped_reason


# ---------------------------------------------------------------------- #
_DEP_PATTERNS = [
    # "express": "^4.18.0",          (package.json)
    re.compile(r'^\s*"([^"]+)":\s*"([^"]+)"\s*,?\s*$'),
    # requests==2.31.0 / requests>=2.0  (requirements.txt, pyproject)
    re.compile(r'^\s*([A-Za-z0-9_.\-\[\]]+?)\s*(==|>=|~=|<=|>|<)\s*'
               r'([A-Za-z0-9_.\-\+]+)\s*$'),
    # express@^4.18.0               (yarn.lock-ish / npm ls style)
    re.compile(r'^\s*([@a-zA-Z0-9_/\-]+)@(\^|~)?([0-9][^\s:,]*)\s*,?\s*$'),
]

_NOISE_KEYS = {"name", "version", "description", "scripts", "dependencies",
               "devDependencies", "license", "main", "type", "private"}


def extract_dep_changes(diff_patch: str) -> list[DepChange]:
    """Parse added/removed dependency lines from a unified diff."""
    current_file = ""
    added: dict[str, tuple[str, str]] = {}   # name -> (old, new)
    removed: dict[str, str] = {}

    def ecosystem(fname: str) -> str:
        if fname.endswith("package.json") or fname.endswith("package-lock.json"):
            return "npm"
        if fname.endswith("requirements.txt") or fname.endswith("pyproject.toml"):
            return "pypi"
        if fname.endswith("go.mod"):
            return "go"
        if fname.endswith("Cargo.toml"):
            return "cargo"
        if fname.endswith("Gemfile.lock"):
            return "rubygems"
        return ""

    def parse_line(line: str) -> tuple[str, str] | None:
        for pat in _DEP_PATTERNS:
            m = pat.match(line)
            if m:
                name = m.group(1)
                if name.lower() in _NOISE_KEYS:
                    return None
                if len(m.groups()) == 3:
                    return name, m.group(3)  # name, version
                return name, m.group(2)
        return None

    for raw in diff_patch.splitlines():
        if raw.startswith("+++ b/"):
            current_file = raw[6:].strip()
            continue
        if raw.startswith("--- a/") or raw.startswith("+++ "):
            continue
        if not current_file:
            continue
        if not any(f in current_file for f in _PKG_FILES):
            continue
        if raw.startswith("+"):
            parsed = parse_line(raw[1:])
            if parsed:
                name, ver = parsed
                old = removed.get(name, "")
                added[name] = (old, ver)
        elif raw.startswith("-"):
            parsed = parse_line(raw[1:])
            if parsed:
                name, ver = parsed
                removed[name] = ver

    changes: list[DepChange] = []
    seen: set[str] = set()
    for name, (old, new) in added.items():
        if name in seen:
            continue
        seen.add(name)
        if not old and name in removed:
            old = removed[name]
        if new and new != old:  # only report actual version changes/adds
            changes.append(DepChange(
                name=name, old=old, new=new,
                ecosystem=ecosystem(current_file), file=current_file,
            ))
    return changes


# ---------------------------------------------------------------------- #
def _default_search(query: str, api_key: str, timeout: float = 15.0) -> list[dict]:
    """Tavily Search endpoint. Bearer auth first; fall back to body key
    (the API has used both shapes across versions)."""
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    body: dict[str, Any] = {
        "query": query,
        "max_results": MAX_RESULTS_PER_QUERY,
        "search_depth": "basic",
    }
    r = httpx.post(TAVILY_ENDPOINT, headers=headers, json=body, timeout=timeout)
    if r.status_code in (401, 403):
        body["api_key"] = api_key
        r = httpx.post(TAVILY_ENDPOINT, json=body, timeout=timeout)
    r.raise_for_status()
    data = r.json()
    return data.get("results", []) or []


def _default_extract(urls: list[str], api_key: str, timeout: float = 15.0) -> dict[str, str]:
    """Tavily Extract endpoint: url -> raw page content. Best-effort."""
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    body: dict[str, Any] = {"urls": urls, "max_results": len(urls)}
    r = httpx.post(TAVILY_EXTRACT_ENDPOINT, headers=headers, json=body, timeout=timeout)
    if r.status_code in (401, 403):
        body["api_key"] = api_key
        r = httpx.post(TAVILY_EXTRACT_ENDPOINT, json=body, timeout=timeout)
    r.raise_for_status()
    out: dict[str, str] = {}
    for item in r.json().get("results", []) or []:
        u = str(item.get("url", ""))
        content = str(item.get("raw_content") or item.get("content") or "")
        if u and content:
            out[u] = content
    return out


def fetch_advisories(
    diff_patch: str,
    api_key: str,
    search_fn: Callable[[str, str], list[dict]] | None = None,
    extract_fn: Callable[[list[str], str], dict[str, str]] | None = None,
) -> AdvisoryReport:
    """Extract changed deps → search advisories → deepen top hits with Extract.

    Network policy: both endpoints run on the default (production) path.
    Injecting `search_fn` stubs the network — Extract then only runs when
    `extract_fn` is also provided (keeps offline tests offline)."""
    if not api_key:
        return AdvisoryReport(skipped_reason="no TAVILY_API_KEY")
    changes = extract_dep_changes(diff_patch)
    if not changes:
        return AdvisoryReport(skipped_reason="no dependency changes in this diff")

    search = search_fn or (lambda q, k: _default_search(q, k))
    extract = extract_fn
    if extract is None and search_fn is None:
        extract = _default_extract  # default path = real network, both endpoints
    report = AdvisoryReport(
        deps_checked=[f"{c.name}@{c.new or '?'}" for c in changes]
    )
    for c in changes[:MAX_QUERIES]:
        ver = c.new.lstrip("^~v=>=") if c.new else ""
        query = f"{c.name} {ver} CVE vulnerability security advisory".strip()
        try:
            results = search(query, api_key)
        except Exception as e:  # noqa: BLE001 — network trouble = skip, not crash
            report.skipped_reason = f"Tavily search failed: {e}"
            return report
        for res in results:
            title = str(res.get("title", "")).lower()
            # keep only security-relevant hits to avoid noise
            if not any(k in title for k in
                       ("cve", "vulnerab", "advisory", "security", "exploit",
                        "ghsa", "overflow", "injection", "xss", "rce")):
                continue
            report.findings.append(Finding(
                package=c.name,
                version=c.new or "?",
                title=str(res.get("title", "")),
                url=str(res.get("url", "")),
                snippet=str(res.get("content", ""))[:300],
            ))

    # Deepen the strongest hits with the Extract endpoint (best-effort:
    # an Extract failure never discards the Search evidence above).
    if report.findings and extract is not None:
        urls: list[str] = []
        for f in report.findings:
            if f.url and f.url not in urls:
                urls.append(f.url)
        try:
            pages = extract(urls[:MAX_EXTRACT_URLS], api_key) or {}
            for f in report.findings:
                content = pages.get(f.url, "")
                if content:
                    f.extracted = str(content)[:600]
                    report.extracted_pages += 1
            if not report.extracted_pages:
                report.extract_note = "Extract returned no content for the top hits"
        except Exception as e:  # noqa: BLE001 — search evidence stands alone
            report.extract_note = f"Extract failed ({str(e)[:120]}) — using Search snippets"
    return report


# ---------------------------------------------------------------------- #
def advisories_to_prompt(report: AdvisoryReport) -> str:
    """Evidence section appended to the review packet."""
    if report.skipped_reason:
        return f"## Dependency advisories\n(skipped: {report.skipped_reason})"
    if not report.findings:
        return (
            "## Dependency advisories\n"
            f"Tavily checked: {', '.join(report.deps_checked) or '—'} — "
            "no known CVEs/advisories found for the new versions."
        )
    endpoints = "Search + Extract" if report.extracted_pages else "Search"
    lines = [
        f"## Dependency advisories (via Tavily {endpoints})",
        f"Checked: {', '.join(report.deps_checked)}",
    ]
    for f in report.findings:
        entry = f"- **{f.package}@{f.version}** — {f.title}\n  source: {f.url}"
        if f.extracted:
            entry += f"\n  extracted: {f.extracted}"
        lines.append(entry)
    if report.extract_note:
        lines.append(f"(extract note: {report.extract_note})")
    return "\n".join(lines)


def advisories_to_markdown(report: AdvisoryReport) -> str:
    if report.skipped_reason == "no TAVILY_API_KEY" or not report.ok:
        return ""
    if not report.findings:
        return ""
    endpoints = "Search + Extract" if report.extracted_pages else "Search"
    lines = ["", f"#### 🔒 Dependency advisories (Tavily {endpoints})", ""]
    for f in report.findings:
        lines.append(f"- **{f.package}@{f.version}** — [{f.title}]({f.url})")
    if report.extract_note:
        lines.append(f"\n_{report.extract_note}_")
    return "\n".join(lines)
