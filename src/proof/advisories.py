"""Dependency advisory evidence via Tavily (Best Use of Tavily track).

When a PR changes dependencies, Proof extracts the affected packages from
the unified diff and searches Tavily (Search endpoint) for CVEs /
advisories on the *new* versions. Findings become a fourth evidence type
in the review packet — the model can cite them, and they render in the
markdown as a "Dependency advisories" section with sources.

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

# Hard cap: keep a review cheap even on dependency-heavy PRs.
MAX_QUERIES = 4
MAX_RESULTS_PER_QUERY = 3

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

    def to_dict(self) -> dict[str, Any]:
        return {
            "package": self.package, "version": self.version,
            "title": self.title, "url": self.url, "snippet": self.snippet,
        }


@dataclass
class AdvisoryReport:
    findings: list[Finding] = field(default_factory=list)
    deps_checked: list[str] = field(default_factory=list)
    skipped_reason: str = ""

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


def fetch_advisories(
    diff_patch: str,
    api_key: str,
    search_fn: Callable[[str, str], list[dict]] | None = None,
) -> AdvisoryReport:
    """Extract changed deps → search advisories for the new versions."""
    if not api_key:
        return AdvisoryReport(skipped_reason="no TAVILY_API_KEY")
    changes = extract_dep_changes(diff_patch)
    if not changes:
        return AdvisoryReport(skipped_reason="no dependency changes in this diff")

    search = search_fn or (lambda q, k: _default_search(q, k))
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
    lines = [
        "## Dependency advisories (via Tavily Search)",
        f"Checked: {', '.join(report.deps_checked)}",
    ]
    for f in report.findings:
        lines.append(
            f"- **{f.package}@{f.version}** — {f.title}\n  source: {f.url}"
        )
    return "\n".join(lines)


def advisories_to_markdown(report: AdvisoryReport) -> str:
    if report.skipped_reason == "no TAVILY_API_KEY" or not report.ok:
        return ""
    if not report.findings:
        return ""
    lines = ["", "#### 🔒 Dependency advisories (Tavily)", ""]
    for f in report.findings:
        lines.append(f"- **{f.package}@{f.version}** — [{f.title}]({f.url})")
    return "\n".join(lines)
