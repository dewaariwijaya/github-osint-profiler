# github-osint-profiler

Build a one-page OSINT profile report for any GitHub username, using only
the public GitHub REST API: profile fields, account age, repository
statistics, language breakdown, most-starred repos, and recent public
activity — explained in plain English, with a short list of findings
worth a closer look.

Everything it reads is data the user chose to make public. No login is
needed, no token is required, and the tool never touches private data:
followers, repos, gists and the public events feed are all public API
resources. It is a recon/reporting tool, not a way to access anything
hidden.

## Usage

No installation needed — Python 3.8+ standard library only.

```sh
# Profile a username (unauthenticated: 60 API requests/hour)
python3 github_osint_profiler.py dewaariwijaya

# Machine-readable output
python3 github_osint_profiler.py octocat --json

# Offline demos (no network needed)
python3 github_osint_profiler.py --sample        # established account
python3 github_osint_profiler.py --sample-new    # brand-new account
```

If you profile many accounts, set a token to raise the limit to 5,000
requests/hour — a fine-grained token with read-only public access is
enough, and it should never be committed anywhere:

```sh
export GITHUB_TOKEN=ghp_your_read_only_token
python3 github_osint_profiler.py someuser
# or: python3 github_osint_profiler.py someuser --token ghp_your_read_only_token
```

Each report costs 3 API requests (profile, repos, public events).
Exit codes: `0` = report generated, `1` = API/network failure,
`2` = usage error or user not found.

## Example run

```sh
$ python3 github_osint_profiler.py dewaariwijaya
GitHub OSINT profile: dewaariwijaya
===================================
Profile: https://github.com/dewaariwijaya

  Name:        —
  Bio:         —
  Company:     —
  Location:    —
  Website:     —
  Email:       — (not public)
  Twitter/X:   —
  Type:        User
  Created:     2023-11-25 (1106 day(s) ago)
  Followers:   0   Following: 0
  Public repos: 19   Public gists: 0
  Hireable:    no

Repositories (19 analysed)
  Total stars received: 0   Total forks received: 0
  Original repos: 18   Forked repos: 1
  Last push to any repo: 2026-12-04

Languages (by repo count):
  Python           15 repos   78.9%  ###############
  HTML              1 repo     5.3%  #
  Shell             1 repo     5.3%  #

Top repos by stars:
  FreeRDP                         0 stars    0 forks  Python
      A safe FreeRDP toolkit: build xfreerdp commands and .rdp files with secure defaults, plus a secure R
  chess-feature-practice          0 stars    0 forks  Python
      Practice repo: small chess evaluator features
  disclosure-practice             0 stars    0 forks  —
  dns-osint-report                0 stars    0 forks  Python
      One-command DNS report for a domain (A, AAAA, MX, NS, TXT, CAA, SOA + DMARC) — public records only.
  email-header-analyzer           0 stars    0 forks  Python
      Explain a saved email's headers in plain English — Received chain, SPF/DKIM/DMARC results, and spoof

Recent public activity (30 events seen):
  CreateEvent            13
  PushEvent              11
  PullRequestEvent        3
  IssuesEvent             2
  ForkEvent               1
  Latest event: 2026-12-03

Findings (3):
  - Sparse profile — no bio, company, location or website listed.
  - No stars on any public repository yet.
  - Heavily focused on one language: Python (15 of 19 repos).

Generated 2026-12-05T23:12:37Z from public GitHub API data only.
```

## What the findings mean

| Finding | What it suggests |
|---------|------------------|
| Very new account (< 30 days) | Little or no history to judge — be extra careful before trusting links, releases or install instructions from it. |
| Sparse profile | No bio, company, location or website. Common for throwaway or single-purpose accounts, but also for people who just value privacy. |
| Most repos are forks | The account mostly copies others' work rather than publishing its own. |
| No stars on any repo | Nobody has starred the work yet — normal for a new account, worth noting for an old one. |
| Heavily focused on one language (≥ 70%) | A specialist, or a single-purpose account. |
| No recent public activity | Nothing in the public events feed — the account may be inactive, or its activity is private. GitHub only keeps roughly the last 90 days / 300 public events, so "no activity" never proves inactivity. |
| Open to work | The hireable flag is set. |

Findings are observations, not accusations. A sparse profile or a new
account is not proof of anything bad — many legitimate users look like
that. Use the report as a starting point, then verify anything that
matters through a second source.

## Limits worth knowing

- **Rate limit:** 60 requests/hour without a token, 5,000/hour with one.
  The tool reports the reset time clearly when the limit is hit.
- **300 repos max:** accounts with more than 300 public repos are
  analysed on their first 300 (most recently updated), and the report
  says so.
- **Public data only:** private repos, private gists, private activity,
  email addresses and anything else the user kept private are invisible
  to this tool — by design. If a field shows "— (not public)", it means
  GitHub did not publish it, not that the tool failed to find it.
- **Usernames:** validated before any request (1–39 characters, letters,
  digits and hyphens, cannot start or end with a hyphen); a deleted or
  renamed account reports "User not found" instead of an empty report.

## Authorised use only

Profile only accounts whose public GitHub data you have a legitimate
reason to look at — your own account, a contributor to a project you
maintain, a job candidate who linked their GitHub, or a public figure.
Do not use profile reports to harass, dox, stalk or impersonate anyone,
and do not combine them with private data from other sources to build a
picture of a private individual. Public does not mean consequence-free:
treat the report as a snapshot of what someone chose to publish, and
respect the rest.
