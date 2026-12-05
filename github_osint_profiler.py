#!/usr/bin/env python3
"""github-osint-profiler — public GitHub profile report from the public API.

Build a one-page profile report for any GitHub username using only the
public, unauthenticated GitHub REST API: profile fields, account age,
repository statistics, language breakdown, most-starred repos, and recent
public activity. Nothing private is touched — the API only returns data
the user chose to make public, and no login is required. An optional
token (``--token`` or the ``GITHUB_TOKEN`` environment variable) raises
the rate limit from 60 to 5,000 requests per hour; use a read-only
fine-grained token and never commit it anywhere.

Usage:
    python3 github_osint_profiler.py <username>
    python3 github_osint_profiler.py <username> --json
    python3 github_osint_profiler.py --sample        # offline demo
    python3 github_osint_profiler.py --sample-new    # offline demo: brand-new account
    python3 github_osint_profiler.py --sample --json

Options:
    --token TOKEN        GitHub personal access token (or set GITHUB_TOKEN)
    --timeout SECONDS    per-request timeout in seconds (default 20)
    --json               machine-readable output instead of the text report

Exit codes: 0 = report generated, 1 = API/network failure,
2 = usage error or user not found.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

API_BASE = "https://api.github.com"
USER_AGENT = "github-osint-profiler/1.0 (+https://github.com/dewaariwijaya/github-osint-profiler)"
MAX_REPO_PAGES = 3          # 100 repos per page -> up to 300 repos analysed
MAX_EVENTS = 30             # one page of the public events feed
RETRIES = 3                 # attempts for transient network / 5xx errors

USERNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")


class ApiError(Exception):
    """A GitHub API call failed in a way the user should hear about."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def parse_time(value):
    """Parse an ISO-8601 timestamp from the GitHub API (or None)."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def age_days(created_at, now):
    created = parse_time(created_at)
    if created is None:
        return None
    return max(0, (now - created).days)


def fetch_json(url, token, timeout):
    """GET a GitHub API URL and return the parsed JSON, with retries."""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers)
    last_error = None
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise ApiError("GitHub returned 404 for " + url, status=404)
            if exc.code == 401:
                raise ApiError(
                    "GitHub rejected the token (401). Check --token / "
                    "GITHUB_TOKEN, or run without a token.",
                    status=401,
                )
            if exc.code == 403:
                remaining = exc.headers.get("X-RateLimit-Remaining")
                reset = exc.headers.get("X-RateLimit-Reset")
                if remaining == "0" and reset:
                    when = datetime.fromtimestamp(
                        int(reset), tz=timezone.utc
                    ).strftime("%Y-%m-%d %H:%M UTC")
                    raise ApiError(
                        "GitHub API rate limit reached (60 requests/hour "
                        "without a token). It resets at " + when + ". "
                        "Set GITHUB_TOKEN to raise the limit to 5,000/hour.",
                        status=403,
                    )
                raise ApiError(
                    "GitHub refused the request (403). The account may be "
                    "suspended, or the API may be blocking this network.",
                    status=403,
                )
            if 500 <= exc.code < 600 and attempt < RETRIES - 1:
                last_error = ApiError(
                    "GitHub returned HTTP %d; retrying..." % exc.code,
                    status=exc.code,
                )
                time.sleep(2 ** attempt)
                continue
            raise ApiError(
                "GitHub returned HTTP %d for %s" % (exc.code, url),
                status=exc.code,
            )
        except urllib.error.URLError as exc:
            last_error = ApiError(
                "Could not reach api.github.com: %s" % exc.reason
            )
            if attempt < RETRIES - 1:
                time.sleep(2 ** attempt)
    raise last_error


def collect_live(username, token, timeout):
    """Pull the three public API resources for a username."""
    user = fetch_json("%s/users/%s" % (API_BASE, username), token, timeout)
    repos = []
    for page in range(1, MAX_REPO_PAGES + 1):
        batch = fetch_json(
            "%s/users/%s/repos?per_page=100&page=%d&sort=updated"
            % (API_BASE, username, page),
            token,
            timeout,
        )
        repos.extend(batch)
        if len(batch) < 100:
            break
    events = fetch_json(
        "%s/users/%s/events/public?per_page=%d" % (API_BASE, username, MAX_EVENTS),
        token,
        timeout,
    )
    return user, repos, events


def load_sample(name):
    """Load a bundled offline fixture (profile, repos, events)."""
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")
    with open(os.path.join(base, name + "_profile.json"), encoding="utf-8") as fh:
        user = json.load(fh)
    with open(os.path.join(base, name + "_repos.json"), encoding="utf-8") as fh:
        repos = json.load(fh)
    with open(os.path.join(base, name + "_events.json"), encoding="utf-8") as fh:
        events = json.load(fh)
    return user, repos, events


def analyse(user, repos, events):
    """Turn the raw API data into a plain-English report dict."""
    now = datetime.now(timezone.utc)
    profile = {
        "login": user.get("login"),
        "name": user.get("name"),
        "bio": user.get("bio"),
        "company": user.get("company"),
        "location": user.get("location"),
        "blog": user.get("blog"),
        "email": user.get("email"),
        "twitter_username": user.get("twitter_username"),
        "type": user.get("type"),
        "site_admin": bool(user.get("site_admin")),
        "hireable": bool(user.get("hireable")),
        "created_at": user.get("created_at"),
        "updated_at": user.get("updated_at"),
        "followers": user.get("followers", 0),
        "following": user.get("following", 0),
        "public_repos": user.get("public_repos", 0),
        "public_gists": user.get("public_gists", 0),
        "html_url": user.get("html_url"),
        "avatar_url": user.get("avatar_url"),
    }
    profile["account_age_days"] = age_days(user.get("created_at"), now)

    total_stars = sum(r.get("stargazers_count", 0) for r in repos)
    total_forks = sum(r.get("forks_count", 0) for r in repos)
    originals = [r for r in repos if not r.get("fork")]
    forks = [r for r in repos if r.get("fork")]

    languages = {}
    for repo in repos:
        lang = repo.get("language")
        if lang:
            languages[lang] = languages.get(lang, 0) + 1
    language_breakdown = [
        {"language": lang, "repos": count,
         "share_pct": round(100.0 * count / len(repos), 1) if repos else 0.0}
        for lang, count in sorted(
            languages.items(), key=lambda item: (-item[1], item[0])
        )
    ]

    top_repos = [
        {
            "name": r.get("name"),
            "full_name": r.get("full_name"),
            "stars": r.get("stargazers_count", 0),
            "forks": r.get("forks_count", 0),
            "language": r.get("language"),
            "description": (r.get("description") or "")[:100],
            "fork": bool(r.get("fork")),
            "pushed_at": r.get("pushed_at"),
            "html_url": r.get("html_url"),
        }
        for r in sorted(
            repos, key=lambda r: (-r.get("stargazers_count", 0), r.get("name") or "")
        )[:5]
    ]

    pushes = [parse_time(r.get("pushed_at")) for r in repos]
    pushes = [p for p in pushes if p is not None]
    last_push = max(pushes) if pushes else None

    event_types = {}
    for event in events:
        event_types[event.get("type")] = event_types.get(event.get("type"), 0) + 1
    latest_event = parse_time(events[0].get("created_at")) if events else None

    findings = []
    account_age = profile["account_age_days"]
    if account_age is not None and account_age < 30:
        findings.append(
            "Very new account — created only %d day(s) ago (%s). New accounts "
            "with no history deserve a closer look before trusting them."
            % (account_age, user.get("created_at", "")[:10])
        )
    elif account_age is not None and account_age < 90:
        findings.append(
            "Recently created account — %d days old." % account_age
        )
    if not any([user.get("bio"), user.get("company"),
                user.get("location"), user.get("blog")]):
        findings.append(
            "Sparse profile — no bio, company, location or website listed."
        )
    if user.get("type") != "User":
        findings.append(
            "This is a %s account, not a personal user account."
            % user.get("type")
        )
    if profile["public_repos"] == 0:
        findings.append("No public repositories at all.")
    else:
        if repos and len(forks) * 2 > len(repos) and len(repos) >= 4:
            findings.append(
                "Most public repos are forks (%d of %d) rather than "
                "original work." % (len(forks), len(repos))
            )
        if total_stars == 0:
            findings.append(
                "No stars on any public repository yet."
            )
        if language_breakdown and language_breakdown[0]["share_pct"] >= 70:
            findings.append(
                "Heavily focused on one language: %s (%d of %d repos)."
                % (language_breakdown[0]["language"],
                   language_breakdown[0]["repos"], len(repos))
            )
    if not events:
        findings.append(
            "No public activity in the recent events feed — the account "
            "may be inactive, or its activity is private."
        )
    elif latest_event is not None:
        quiet_days = max(0, (now - latest_event).days)
        if quiet_days > 90:
            findings.append(
                "Last public activity was %d days ago (%s)."
                % (quiet_days, latest_event.strftime("%Y-%m-%d"))
            )
    if profile["hireable"]:
        findings.append("Open to work — the hireable flag is set.")

    return {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "GitHub public REST API (no authentication data used "
                  "beyond an optional read-only token)",
        "profile": profile,
        "repos_analysed": len(repos),
        "repos_truncated": len(repos) >= MAX_REPO_PAGES * 100,
        "totals": {
            "stars": total_stars,
            "forks_received": total_forks,
            "original_repos": len(originals),
            "forked_repos": len(forks),
        },
        "language_breakdown": language_breakdown,
        "top_repos_by_stars": top_repos,
        "last_push_at": last_push.strftime("%Y-%m-%dT%H:%M:%SZ") if last_push else None,
        "recent_activity": {
            "events_seen": len(events),
            "event_types": dict(sorted(
                event_types.items(), key=lambda item: (-item[1], item[0])
            )),
            "latest_event_at": latest_event.strftime("%Y-%m-%dT%H:%M:%SZ")
            if latest_event else None,
        },
        "findings": findings,
    }


def render_text(report):
    """Render the report dict as a plain-text report."""
    p = report["profile"]
    lines = []
    lines.append("GitHub OSINT profile: %s" % p["login"])
    lines.append("=" * (22 + len(p["login"])))
    lines.append("Profile: %s" % p["html_url"])
    lines.append("")
    lines.append("  Name:        %s" % (p["name"] or "—"))
    lines.append("  Bio:         %s" % (p["bio"] or "—"))
    lines.append("  Company:     %s" % (p["company"] or "—"))
    lines.append("  Location:    %s" % (p["location"] or "—"))
    lines.append("  Website:     %s" % (p["blog"] or "—"))
    lines.append("  Email:       %s" % (p["email"] or "— (not public)"))
    lines.append("  Twitter/X:   %s" % (
        ("@" + p["twitter_username"]) if p["twitter_username"] else "—"))
    lines.append("  Type:        %s%s" % (
        p["type"], " (site admin)" if p["site_admin"] else ""))
    lines.append("  Created:     %s (%s day(s) ago)" % (
        (p["created_at"] or "—")[:10],
        p["account_age_days"] if p["account_age_days"] is not None else "?"))
    lines.append("  Followers:   %d   Following: %d" % (
        p["followers"], p["following"]))
    lines.append("  Public repos: %d   Public gists: %d" % (
        p["public_repos"], p["public_gists"]))
    lines.append("  Hireable:    %s" % ("yes" if p["hireable"] else "no"))
    lines.append("")
    lines.append("Repositories (%d analysed%s)" % (
        report["repos_analysed"],
        "; first 300 only" if report["repos_truncated"] else ""))
    lines.append("  Total stars received: %d   Total forks received: %d" % (
        report["totals"]["stars"], report["totals"]["forks_received"]))
    lines.append("  Original repos: %d   Forked repos: %d" % (
        report["totals"]["original_repos"], report["totals"]["forked_repos"]))
    lines.append("  Last push to any repo: %s" % (
        (report["last_push_at"] or "—")[:10]))
    lines.append("")
    lines.append("Languages (by repo count):")
    if report["language_breakdown"]:
        for entry in report["language_breakdown"]:
            bar = "#" * max(1, int(entry["share_pct"] / 5))
            lines.append("  %-15s %3d repo%s  %5.1f%%  %s" % (
                entry["language"], entry["repos"],
                " " if entry["repos"] == 1 else "s",
                entry["share_pct"], bar))
    else:
        lines.append("  — (no languages reported)")
    lines.append("")
    lines.append("Top repos by stars:")
    if report["top_repos_by_stars"]:
        for repo in report["top_repos_by_stars"]:
            tag = " [fork]" if repo["fork"] else ""
            lines.append("  %-28s %4d star%s  %3d fork%s  %s%s" % (
                repo["name"] or "?", repo["stars"],
                " " if repo["stars"] == 1 else "s",
                repo["forks"],
                " " if repo["forks"] == 1 else "s",
                repo["language"] or "—", tag))
            if repo["description"]:
                lines.append("      %s" % repo["description"])
    else:
        lines.append("  — (no repos)")
    lines.append("")
    activity = report["recent_activity"]
    lines.append("Recent public activity (%d events seen):" % activity["events_seen"])
    if activity["event_types"]:
        for event_type, count in activity["event_types"].items():
            lines.append("  %-22s %d" % (event_type, count))
        lines.append("  Latest event: %s" % (
            (activity["latest_event_at"] or "—")[:10]))
    else:
        lines.append("  — (no recent public events)")
    lines.append("")
    lines.append("Findings (%d):" % len(report["findings"]))
    if report["findings"]:
        for finding in report["findings"]:
            lines.append("  - %s" % finding)
    else:
        lines.append("  - Nothing notable — an established, active profile.")
    lines.append("")
    lines.append("Generated %s from public GitHub API data only." %
                 report["generated_at"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Build a public-data OSINT profile report for a GitHub "
                    "username, using only the public GitHub REST API."
    )
    parser.add_argument("username", nargs="?",
                        help="GitHub username to profile")
    parser.add_argument("--sample", action="store_true",
                        help="offline demo using the bundled sample profile")
    parser.add_argument("--sample-new", action="store_true",
                        help="offline demo using the bundled brand-new account")
    parser.add_argument("--token", default=os.environ.get("GITHUB_TOKEN"),
                        help="GitHub token (or set GITHUB_TOKEN); optional, "
                             "only raises the API rate limit")
    parser.add_argument("--timeout", type=float, default=20,
                        help="per-request timeout in seconds (default 20)")
    parser.add_argument("--json", action="store_true",
                        help="machine-readable JSON output")
    args = parser.parse_args(argv)

    if args.sample or args.sample_new:
        if args.username:
            parser.error("--sample / --sample-new take no username")
        name = "sample_new" if args.sample_new else "sample"
        try:
            user, repos, events = load_sample(name)
        except (OSError, json.JSONDecodeError) as exc:
            print("Could not load bundled sample data: %s" % exc, file=sys.stderr)
            return 1
    else:
        if not args.username:
            parser.error("a username is required (or use --sample)")
        if not USERNAME_RE.match(args.username):
            print("Invalid GitHub username: %r — usernames are 1-39 "
                  "characters, letters, digits and hyphens, and cannot start "
                  "or end with a hyphen." % args.username, file=sys.stderr)
            return 2
        try:
            user, repos, events = collect_live(
                args.username, args.token, args.timeout)
        except ApiError as exc:
            if exc.status == 404:
                print("User not found: %s — check the spelling, or the "
                      "account may have been deleted or renamed."
                      % args.username, file=sys.stderr)
                return 2
            print("Error: %s" % exc, file=sys.stderr)
            return 1

    report = analyse(user, repos, events)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(render_text(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
