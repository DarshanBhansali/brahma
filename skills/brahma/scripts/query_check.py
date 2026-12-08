#!/usr/bin/env python3
"""Check researcher queries against the research do-not-use list, and fetch approved requests.

Usage:
    python -I query_check.py --terms <do_not_use.txt> --results <file> [<file> ...]
    python -I query_check.py --terms <do_not_use.txt> --request <request.json> --repo <repo>
                             --approved-sha256 <digest> --out <new path> [--config <config.json>]
    python -I query_check.py --terms <do_not_use.txt> --preflight <url> [<url> ...]

--terms holds one term per line; blank lines and lines starting with # are
skipped. Each --results file is one researcher's returned JSON (a ```json
fence around it is tolerated); its "queries" list is checked.

Each query is URL-decoded (percent escapes, and + as a space, until it stops
changing, at most three passes), NFKC-normalised and casefolded. A term of four
or more letters and digits matches when, with everything but letters and
digits removed, it appears inside one whitespace-free token of the query, or a
run of whole query words spells it exactly, so "foo bar" matches "Foo+Bar",
"foo-bar", "foo_bar" and "FooBar", but "acme_log" does not match "acme logging".
A term written as several words (a name) also matches its plural or possessive
("pat examples", "acme universities", "acme university's"). A shorter term
matches only as whole words in order, so "uc" does not match "education".

Fails closed: a missing or unreadable terms file or results file, a results
file that is not JSON, or a "queries" value that is missing, empty or not a
list of strings is an error, never a pass.

Prints {"files": [{"file", "checked", "hits": [{"query", "term"}], "error"}]}
and exits 0 when every file is clean, 1 when any query holds a term, 2 when any
file could not be checked.

--request takes a local JSON file whose exact bytes the user approved (their
SHA-256 is --approved-sha256). It holds one of:
  - one HTTPS URL: fetched once into the new file --out;
  - a list of HTTPS URLs (a batch, at most 50): every URL is checked before any
    is fetched, then each is fetched into the new folder --out, with index.json
    and a readable .txt beside every HTML page;
  - {"web_search": "<plain words>"}: checked the same way but not fetched; the
    lead runs exactly that query with the host's web search tool and saves the
    results to --out.
A URL on a known API host must match that API's routes. Any other host is a
public page: it must be a public DNS name that resolves only to public
addresses, and not a reserved, private or blocked host (Google Scholar, DBLP and
the PyPI inspector block automated access, so they are never fetched). The config's "research"
object (config.json, overlaid by the user's local config) adds blocked hosts
and private domains. Redirects are re-checked at every hop. A page that answers
with a bot check is recorded as unavailable and never retried. Semantic Scholar
requests carry SEMANTIC_SCHOLAR_API_KEY, and GitHub API requests GITHUB_TOKEN, as
headers when they are set; keys never appear in a URL. Pages honour the host's
robots.txt for the "brahma-research" agent, and requests to one host are paced.
A capture keeps its file type (.pdf, .json, .html, .xml, .txt); PDFs may be up
to 25 MB, other responses 2 MB. GitHub README and file contents are fetched as raw
text. OpenAlex's notice addressed to AI agents is removed from its responses.

In a batch, a URL with a withheld term refuses the whole batch (nothing is
fetched); any other refused URL is recorded in index.json with its reason and the
rest are fetched. Fragments (#...) are stripped. Each entry records the HTTP status.

--policy <policy.json> --policy-sha256 <digest> replaces per-request approval with one
approved run policy: {"hosts": [...], "public_pages": bool, "max_requests": n,
"max_searches": n}. Every URL must be on a listed host (or a public page when
public_pages is true), and the run's totals, kept beside it in <policy stem>.usage.json
(policy.usage.json for policy.json), stay
under the caps; anything else is refused. All other checks are unchanged.

--request <search.json> --save-search <host output file> --repo <repo> --out <new folder>,
with the same --approved-sha256 (or --policy and --policy-sha256) as its approval, saves an approved web search's results without retyping them: the host tool's "Links: [...]"
list becomes results, the rest its summary, written as 001.json with an index.json entry whose
status is "search" (results are leads, never counted as fetched). Nothing is fetched. A search
counts against max_searches when it is saved, not when it is approved.

A captured PDF also gets a best-effort NNN.extracted.txt (text drawn from its content streams,
standard library only), unless too little readable text comes out.

--results accepts an empty "queries" list only from a return that lists no sources (a planning
pass, a second opinion); every proposed next_reads request is checked with the queries.

--preflight URL [URL ...] checks routes, hosts and robots.txt for sources the user
names, without fetching the pages, and prints one line of JSON per URL.
"""

import argparse
import ipaddress
import json
import os
import re
import socket
import sys
import time
import unicodedata
import zlib
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote_plus, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

sys.path.insert(0, str(Path(__file__).resolve().parent))

MIN_SQUASHED = 4
MAX_RESPONSE = 2_000_000
MAX_PDF = 25_000_000
MAX_ROBOTS = 500_000
MAX_SEARCH = 400
MAX_BATCH = 50
MAX_REDIRECTS = 3
USER_AGENT = "brahma-research/1.8"
ROBOTS_AGENT = "brahma-research"
PACE_DEFAULT = 1.0                                   # seconds between requests to one host
PACE = {"export.arxiv.org": 3.0, "api.semanticscholar.org": 1.1}
EXTENSIONS = (("vnd.github.raw", ".txt"), ("pdf", ".pdf"), ("json", ".json"), ("html", ".html"), ("xml", ".xml"), ("atom", ".xml"),
              ("markdown", ".md"), ("text/plain", ".txt"))
DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "assets" / "config.json"
PUBLIC_ROUTES = {
    "export.arxiv.org": r"/api/query",
    "api.crossref.org": r"/works",
    "api.openalex.org": r"/works(?:/[A-Za-z0-9:._/-]+)?",
    "api.github.com": (r"/(?:search/(?:repositories|issues)|advisories|repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
                       r"(?:/(?:contents(?:/[A-Za-z0-9_.@%+/-]*)?|readme|issues(?:/\d+(?:/comments)?)?"
                       r"|releases|tags|languages|topics|commits))?)"),
    "pypi.org": (r"/(?:pypi/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?/json"
                 r"|project/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?/?)"),
    "hn.algolia.com": r"/api/v1/(?:search(?:_by_date)?|items/\d+)",
    "api.semanticscholar.org": r"/graph/v1/paper/(?:search(?:/bulk)?|[A-Za-z0-9:._/-]+)",
    "api2.openreview.net": r"/notes(?:/search)?",
}
# Hosts that refuse automated access: never fetched, whatever the config says.
BLOCKED_HOSTS = ("scholar.google.com", "dblp.org", "dblp.uni-trier.de", "inspector.pypi.io")
RESERVED_SUFFIXES = ("localhost", "local", "internal", "intranet", "lan", "home", "corp", "test", "invalid",
                     "example", "home.arpa", "onion")
HOST_SYNTAX = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,62}")
BOT_CHECK = re.compile(rb"(?i)captcha|not a bot|are you a robot|are you human|verify you are human|"
                       rb"client challenge|checking your browser|just a moment\.\.\.|challenge-platform|cf-chl")
REFUSED = "outbound URL is outside the approved HTTPS endpoints"


def normalise(text):
    for _ in range(3):
        decoded = unquote_plus(text)
        if decoded == text:
            break
        text = decoded
    return "".join(ch for ch in unicodedata.normalize("NFKC", text).casefold()
                   if unicodedata.category(ch) != "Cf")


def squash(text):
    return re.sub(r"[\W_]+", "", text)


def words(text):
    return re.findall(r"[^\W_]+", text)


def matches(term, query):
    term_n = normalise(term)
    query_n = normalise(query)
    if len(squash(term_n)) >= MIN_SQUASHED:
        # Inside one whitespace-free token separators fuse (acme_log, AcmeLogger, acme-log.py); across
        # spaces only a run of whole words spelling the term matches, so "acme logging" is not "acme_log".
        # A term written as words (a name) also matches its plural, so "pat examples" is "pat example".
        target = squash(term_n)
        if any(target in squash(token) for token in query_n.split()):
            return True
        plurals = {target + "s", target + "es"} | ({target[:-1] + "ies"} if target.endswith("y") else set())
        named = len(term_n.split()) > 1
        query_w = words(query_n)
        for i in range(len(query_w)):
            joined = ""
            for word in query_w[i:]:
                joined += word
                if joined == target or (named and joined in plurals):
                    return True
                if len(joined) >= len(target):
                    break
        return False
    term_w = words(term_n)
    query_w = words(query_n)
    if not term_w:
        return False
    span = len(term_w)
    return any(query_w[i : i + span] == term_w for i in range(len(query_w) - span + 1))


def read_terms(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    terms = []
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#"):
            terms.append(line)
    return terms


def read_queries(path):
    text = Path(path).read_text(encoding="utf-8").strip()
    fence = re.match(r"^```[A-Za-z]*\s*\n(.*)\n```\s*$", text, re.S)
    if fence:
        text = fence.group(1)
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("the results are not a JSON object")
    queries = data.get("queries")
    if not isinstance(queries, list):
        raise ValueError('"queries" is missing or not a list')
    if not queries and data.get("sources"):
        # Empty is fine only for a return that cites nothing (a planning pass, a second opinion).
        raise ValueError('"queries" is empty but the return lists sources')
    if not all(isinstance(q, str) for q in queries):
        raise ValueError('"queries" holds a value that is not a string')
    proposed = [r.get("request") for r in data.get("next_reads") or [] if isinstance(r, dict)]
    proposed = [r if isinstance(r, str) else json.dumps(r) for r in proposed if r]
    if not queries and not proposed:
        raise ValueError("the return has no queries and proposes no reads")
    return queries + proposed


def check_file(path, terms):
    entry = {"file": str(path), "checked": 0, "hits": [], "error": None}
    try:
        queries = read_queries(path)
    except (OSError, ValueError) as exc:  # json.JSONDecodeError is a ValueError
        entry["error"] = f"{type(exc).__name__}: {exc}"
        return entry
    entry["checked"] = len(queries)
    for n, query in enumerate(queries, 1):
        for term in terms:
            if matches(term, query):
                entry["hits"].append({"query": n, "term": term})
    return entry


def load_policy(config_path=None):
    """Blocked hosts and private domains: the built-in list plus config.json and the local overlay."""
    import config_io

    research = config_io.load(config_path or DEFAULT_CONFIG).get("research") or {}
    if not isinstance(research, dict):
        raise ValueError('config "research" must be an object')
    lists = {}
    for key in ("blocked_hosts", "private_domains"):
        values = research.get(key) or []
        if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
            raise ValueError(f'config research.{key} must be a list of host names')
        lists[key] = tuple(v.strip().lower().strip(".") for v in values)
    return {"blocked": BLOCKED_HOSTS + lists["blocked_hosts"], "private": lists["private_domains"]}


def under(host, domain):
    return host == domain or host.endswith("." + domain)


def check_public_host(host, policy):
    try:
        ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        pass
    else:
        raise ValueError(REFUSED + ": an address, not a public host name")
    if not HOST_SYNTAX.fullmatch(host) or any(under(host, s) for s in RESERVED_SUFFIXES):
        raise ValueError(REFUSED + ": not a public host name")
    if any(under(host, d) for d in policy["blocked"]):
        raise ValueError(REFUSED + ": the host blocks automated access")
    if any(under(host, d) for d in policy["private"]):
        raise ValueError(REFUSED + ": the host is marked private")


def validate_outbound(value, terms, policy=None):
    # Refuse ambiguous or repeatedly encoded values before term matching.
    if not isinstance(value, str) or not value or len(value) > 8192:
        raise ValueError("missing or oversize outbound input")
    decoded = unicodedata.normalize("NFKC", value)
    for _ in range(8):
        next_value = unquote_plus(decoded)
        if next_value == decoded:
            break
        decoded = next_value
    else:
        raise ValueError("over-encoded outbound input")
    if any(unicodedata.category(ch)[0] == "C" for ch in decoded):
        raise ValueError("outbound input contains control characters")
    if any(matches(term, decoded) for term in terms):
        raise ValueError("outbound input contains a withheld term")
    url = urlsplit(value)
    host = (url.hostname or "").lower().rstrip(".")
    if (url.scheme != "https" or not host or url.port not in (None, 443) or url.username is not None
            or url.password is not None or url.fragment or "\\" in value or any(ch.isspace() for ch in value)
            or any(part in (".", "..") for part in url.path.split("/"))):
        raise ValueError(REFUSED)
    route = PUBLIC_ROUTES.get(host)
    if route is not None:
        if not re.fullmatch(route, url.path):
            raise ValueError(REFUSED)
        if host == "api.github.com" and url.path == "/advisories" and "," in decoded:
            # A combined affects= list silently drops packages; ask once per package.
            raise ValueError(REFUSED + ": one package per advisories request")
        return value
    check_public_host(host, policy if policy is not None else load_policy())
    return value


def check_resolves_public(host, resolver=None):
    try:
        infos = (resolver or socket.getaddrinfo)(host, 443, type=socket.SOCK_STREAM)
    except OSError:
        raise ValueError(REFUSED + ": the host does not resolve") from None
    addresses = {str(info[4][0]) for info in infos}
    if not addresses or not all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses):
        raise ValueError(REFUSED + ": the host resolves to a private address")


def validate_search(query, terms):
    # A web search query is plain words: no URL, no operators, no control characters, no withheld term.
    if not isinstance(query, str) or not query.strip() or len(query) > MAX_SEARCH:
        raise ValueError("missing or oversize web search query")
    text = unicodedata.normalize("NFKC", query)
    if any(unicodedata.category(ch)[0] == "C" for ch in text):
        raise ValueError("web search query contains control characters")
    if "://" in text or re.search(r"(?i)\b(?:site|inurl|filetype):", text):
        raise ValueError("web search query must be plain words")
    if any(matches(term, text) for term in terms):
        raise ValueError("web search query contains a withheld term")
    return query


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class CheckedRedirect(HTTPRedirectHandler):
    """Follow a page's redirects only to targets that pass the same checks."""
    max_redirections = MAX_REDIRECTS

    def __init__(self, terms, policy, resolver=None):
        super().__init__()
        self.terms, self.policy, self.resolver = terms, policy, resolver

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = validate_outbound(newurl, self.terms, self.policy)
        host = urlsplit(target).hostname
        if host not in PUBLIC_ROUTES:
            check_resolves_public(host, self.resolver)
        return super().redirect_request(req, fp, code, msg, headers, target)


class TextExtractor(HTMLParser):
    """The readable text of an HTML page: no scripts, styles or markup."""
    SKIP = {"script", "style", "noscript", "svg", "template"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "section", "article",
             "header", "footer", "blockquote", "table", "ul", "ol", "dd", "dt", "title"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skipping = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skipping += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skipping:
            self.skipping -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)

    def text(self):
        lines = (re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in "".join(self.parts).split("\n"))
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


PDF_STREAM_START = re.compile(rb"stream\r?\n")
PDF_TOKEN = re.compile(rb"\((?:\\.|[^\\()])*\)|T\*|T[jJdD]\b|ET\b|'|\"|-\d+(?:\.\d+)?")
PDF_ESCAPE = re.compile(rb"\\([nrtbf()\\]|[0-7]{1,3}|\r?\n)")
PDF_ESCAPES = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"", b"f": b"", b"(": b"(", b")": b")", b"\\": b"\\"}
MAX_PDF_STREAM = 4_000_000


def pdf_unescape(match):
    code = match.group(1)
    if code[:1].isdigit():
        return bytes([int(code, 8) & 255])
    return PDF_ESCAPES.get(code, b"")


def pdf_text(body):
    """Best-effort text of a PDF with the standard library: the literal strings shown in its
    Flate-compressed content streams, in order. Fonts with custom encodings come out unreadable, so
    it returns None when too little readable text is found and no misleading text file is written."""
    chunks, pos = [], 0
    while True:
        start = PDF_STREAM_START.search(body, pos)
        if not start:
            break
        end = body.find(b"endstream", start.end())
        if end < 0:
            break
        pos = end + 9
        raw = body[start.end():end]
        try:
            data = zlib.decompressobj().decompress(raw, MAX_PDF_STREAM)
        except zlib.error:
            continue                                # images, fonts and other binary streams
        if b"BT" not in data:
            continue
        for token in PDF_TOKEN.finditer(data):
            value = token.group(0)
            if value.startswith(b"("):
                chunks.append(PDF_ESCAPE.sub(pdf_unescape, value[1:-1]).decode("latin-1"))
            elif value in (b"TJ", b"Tj", b"'", b'"'):
                continue
            elif value.startswith(b"-"):            # a TJ kerning gap this wide is a word space
                if float(value) <= -200:
                    chunks.append(" ")
            else:                                   # a text move or the end of a text block
                chunks.append("\n" if value in (b"T*", b"ET", b"TD") else " ")
    text = re.sub(r"[ \t]+", " ", "".join(chunks))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    dense = re.sub(r"\s", "", text)
    letters = sum(ch.isalpha() for ch in dense)
    return text if len(dense) >= 200 and letters >= 0.6 * len(dense) else None


def html_text(body, content_type):
    charset = re.search(r"charset=([\w-]+)", content_type or "", re.I)
    extractor = TextExtractor()
    extractor.feed(body.decode(charset.group(1) if charset else "utf-8", errors="replace"))
    return extractor.text()


def extension(content_type):
    kind = (content_type or "").lower()
    return next((ext for key, ext in EXTENSIONS if key in kind), ".bin")


class Session:
    """Fetch checked URLs: robots.txt per host, pacing per host, keys as headers."""

    def __init__(self, terms, policy=None, opener=None, resolver=None, sleep=time.sleep, clock=time.monotonic,
                 robots=True):
        self.terms, self.policy, self.opener, self.resolver = terms, policy, opener, resolver
        self.sleep, self.clock, self.robots = sleep, clock, robots
        self.rules, self.last, self.status = {}, {}, None

    def _policy_for(self, value):
        if self.policy is None and urlsplit(value).hostname not in PUBLIC_ROUTES:
            self.policy = load_policy()
        return self.policy

    def _pace(self, host):
        gap = PACE.get(host, PACE_DEFAULT)
        last = self.last.get(host)
        if last is not None:
            wait = gap - (self.clock() - last)
            if wait > 0:
                self.sleep(wait)
        self.last[host] = self.clock()

    def _open(self, target, host, api, limit):
        headers = {"User-Agent": USER_AGENT,
                   "Accept": "application/json, application/atom+xml, text/plain" if api
                   else "text/html, application/pdf;q=0.95, text/plain;q=0.9, application/json;q=0.8, */*;q=0.1"}
        path = urlsplit(target).path
        if host == "api.github.com" and (path.endswith("/readme") or "/contents/" in path):
            headers["Accept"] = "application/vnd.github.raw"   # file text, not base64 JSON
        s2_key = os.environ.get("SEMANTIC_SCHOLAR_API_KEY", "").strip()
        if s2_key and host == "api.semanticscholar.org":
            headers["x-api-key"] = s2_key
        gh_token = os.environ.get("GITHUB_TOKEN", "").strip()
        if gh_token and host == "api.github.com":
            headers["Authorization"] = f"Bearer {gh_token}"
        opener = self.opener or build_opener(NoRedirect() if api else
                                             CheckedRedirect(self.terms, self.policy, self.resolver))
        self._pace(host)
        with opener.open(Request(target, headers=headers), timeout=30) as response:
            self.status = getattr(response, "status", None) or 200
            content_type = response.headers.get("Content-Type", "") if getattr(response, "headers", None) else ""
            cap = limit or (MAX_PDF if "pdf" in content_type.lower() else MAX_RESPONSE)
            body = response.read(cap + 1)
        if len(body) > cap:
            raise ValueError("outbound response exceeds the local processing limit")
        return body, content_type

    def _allowed(self, target, host):
        if not self.robots or host in PUBLIC_ROUTES:
            return True
        rules = self.rules.get(host)
        if rules is None:
            rules = RobotFileParser()
            try:
                body, _ = self._open(f"https://{host}/robots.txt", host, False, MAX_ROBOTS)
            except HTTPError as exc:
                exc.close()
                if exc.code in (401, 403):
                    rules.disallow_all = True
                else:                                   # no robots.txt: nothing is disallowed
                    rules.allow_all = True
            except (URLError, OSError, ValueError):
                raise ValueError("robots.txt for the host is unavailable; the page is not fetched") from None
            else:
                rules.parse(body.decode("utf-8", errors="replace").splitlines())
            self.rules[host] = rules
        return rules.can_fetch(ROBOTS_AGENT, target)

    def fetch(self, value):
        """Fetch one checked URL; return (body, content type)."""
        target = validate_outbound(value, self.terms, self._policy_for(value))
        host = urlsplit(target).hostname
        api = host in PUBLIC_ROUTES
        if not api:
            check_resolves_public(host, self.resolver)
            if not self._allowed(target, host):
                raise ValueError("the host's robots.txt disallows this page")
        body, content_type = self._open(target, host, api, None)
        if not api and "html" in content_type and BOT_CHECK.search(body[:20000]):
            raise ValueError("the page answered with a bot check; it is not retried")
        if host == "api.openalex.org" and "json" in content_type:
            body = strip_openalex_notice(body)
        return body, content_type

    def preflight(self, value):
        """Check a URL's route, host and robots.txt without fetching the page."""
        target = validate_outbound(value, self.terms, self._policy_for(value))
        host = urlsplit(target).hostname
        if host not in PUBLIC_ROUTES:
            check_resolves_public(host, self.resolver)
            if not self._allowed(target, host):
                raise ValueError("the host's robots.txt disallows this page")
        return target


def strip_openalex_notice(body):
    """Drop OpenAlex's meta.notice (text addressed to AI agents); keep the rest byte-for-byte meaningful."""
    try:
        data = json.loads(body)
    except ValueError:
        return body
    if isinstance(data, dict) and isinstance(data.get("meta"), dict) and "notice" in data["meta"]:
        data["meta"].pop("notice")
        return json.dumps(data).encode("utf-8")
    return body


def fetch_page(value, terms, opener=None, policy=None, resolver=None, session=None):
    """Fetch one checked URL; return (body, content type)."""
    return (session or Session(terms, policy, opener, resolver)).fetch(value)


def fetch_outbound(value, terms, opener=None, policy=None, resolver=None):
    # The dispatcher consumes exactly the string that passed the local check.
    return fetch_page(value, terms, opener, policy, resolver)[0]


def capture_batch(urls, folder, terms, opener=None, policy=None, resolver=None, session=None):
    if not 1 <= len(urls) <= MAX_BATCH or not all(isinstance(u, str) for u in urls):
        raise ValueError(f"a batch holds 1 to {MAX_BATCH} URLs")
    session = session or Session(terms, policy, opener, resolver)
    cleaned, refused = [], {}
    for n, url in enumerate(urls, 1):
        url = url.split("#", 1)[0]                       # a fragment is never sent; drop it
        cleaned.append(url)
        try:
            validate_outbound(url, terms, session._policy_for(url))
        except ValueError as exc:
            if "withheld" in str(exc):                   # a private term voids the whole batch
                raise
            refused[n] = str(exc)
    folder.mkdir()
    index = []
    for n, url in enumerate(cleaned, 1):
        entry = {"n": n, "url": url}
        if url != urls[n - 1]:
            entry["fragment_removed"] = True
        if n in refused:
            entry.update(status="refused", reason=refused[n][:200])
            index.append(entry)
            continue
        session.status = None
        try:
            body, content_type = session.fetch(url)
        except (ValueError, OSError, HTTPError, URLError) as exc:
            if isinstance(exc, HTTPError):
                exc.close()
                entry["status_code"] = exc.code
                reason = f"HTTP {exc.code} {exc.reason or ''}".strip()
            else:
                reason = str(getattr(exc, "reason", exc)) or type(exc).__name__
            entry.update(status="unavailable", reason=reason[:200])
        else:
            name = f"{n:03d}{extension(content_type)}"
            (folder / name).write_bytes(body)
            entry.update(status="captured", status_code=session.status, bytes=len(body),
                         content_type=content_type, body=name)
            text = html_text(body, content_type) if "html" in content_type else (
                pdf_text(body) if name.endswith(".pdf") else None)
            if text is not None:
                (folder / f"{n:03d}.extracted.txt").write_text(text, encoding="utf-8")
                entry["text"] = f"{n:03d}.extracted.txt"
        index.append(entry)
    (folder / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    return {"batch": len(urls), "captured": sum(e["status"] == "captured" for e in index),
            "refused": sum(e["status"] == "refused" for e in index)}


def require_private(repo, paths):
    """Inside a git work tree the paths must be Git-excluded; outside one there is no repository to
    commit them to, so nothing is checked."""
    from snapshot import git_bytes, require_excluded
    try:
        inside = git_bytes(repo, "rev-parse", "--is-inside-work-tree").strip() == b"true"
    except (OSError, RuntimeError):
        inside = False
    if inside:
        require_excluded(repo, paths)


def load_run_policy(repo, run_policy, run_policy_approval, payload):
    """Check the approved run policy covers this request; return (usage_path, usage, spend)."""
    from run_state import digest, private_path

    run_policy = private_path(repo, run_policy)
    usage_path = run_policy.with_name(run_policy.stem + ".usage.json")
    require_private(repo, [run_policy, usage_path])
    if digest(run_policy.read_bytes()) != run_policy_approval:
        raise ValueError("run policy does not match its approved bytes")
    usage = json.loads(usage_path.read_text(encoding="utf-8")) if usage_path.exists() else {}
    return usage_path, usage, within_policy(json.loads(run_policy.read_bytes()), payload, usage)


def record_usage(usage_path, usage, spend):
    usage["requests"] = usage.get("requests", 0) + spend[0]
    usage["searches"] = usage.get("searches", 0) + spend[1]
    usage_path.write_text(json.dumps(usage), encoding="utf-8")


def within_policy(rules, payload, usage):
    """Raise unless the request fits an approved run policy; return (requests, searches) it uses."""
    if isinstance(payload, dict):
        if usage.get("searches", 0) + 1 > int(rules.get("max_searches", 0)):
            raise ValueError("web search is past the policy's max_searches")
        return 0, 1
    urls = payload if isinstance(payload, list) else [payload]
    hosts = [str(h).lower() for h in rules.get("hosts", [])]
    for url in urls:
        host = (urlsplit(str(url)).hostname or "").lower()
        if any(under(host, allowed) for allowed in hosts):
            continue
        if rules.get("public_pages") and host not in PUBLIC_ROUTES:
            continue
        raise ValueError(f"{url} is outside the approved policy")
    if usage.get("requests", 0) + len(urls) > int(rules.get("max_requests", 0)):
        raise ValueError("request is past the policy's max_requests")
    return len(urls), 0


def parse_search_output(text):
    """The host web search tool's output: its "Links: [...]" JSON list, and the rest as its summary."""
    start = text.find("Links:")
    results, summary = [], text
    if start >= 0:
        bracket = text.find("[", start)
        if bracket >= 0:
            links, end = json.JSONDecoder().raw_decode(text[bracket:])
            results = [{"title": str(l.get("title", "")), "url": str(l.get("url", "")), "snippet": str(l.get("snippet", ""))}
                       for l in links if isinstance(l, dict) and l.get("url")]
            summary = (text[:start] + text[bracket + end:]).strip()
    return results, summary[:20_000]


def save_search(repo, output, request, host_output, terms, approval=None, run_policy=None,
                run_policy_approval=None):
    """Write an approved web search's results as a batch folder: index.json plus 001.json. The entry's
    status is "search", so research_check never counts a result URL as fetched. Under a run policy
    the search counts against max_searches here, once it is saved."""
    from run_state import digest, private_path

    repo = Path(repo).resolve()
    request, output = private_path(repo, request), private_path(repo, output)
    require_private(repo, [request, output])
    raw = request.read_bytes()
    payload = json.loads(raw)
    if not isinstance(payload, dict) or set(payload) != {"web_search"}:
        raise ValueError("the request is not a web search")
    usage_path = None
    if run_policy is not None:
        usage_path, usage, spend = load_run_policy(repo, run_policy, run_policy_approval, payload)
    elif approval is None or digest(raw) != approval:
        raise ValueError("web search does not match its approved bytes")
    query = validate_search(payload["web_search"], terms)
    if output.exists():
        raise FileExistsError(str(output))
    results, summary = parse_search_output(Path(host_output).read_text(encoding="utf-8"))
    output.mkdir(parents=True)
    (output / "001.json").write_text(json.dumps({"query": query, "results": results, "host_summary": summary},
                                                indent=2), encoding="utf-8")
    (output / "index.json").write_text(json.dumps([{"n": 1, "url": "web-search:" + query, "status": "search",
                                                    "body": "001.json", "results": len(results)}], indent=2),
                                       encoding="utf-8")
    if usage_path is not None:
        record_usage(usage_path, usage, spend)
    return {"query": query, "results": len(results)}


def capture_outbound(repo, output, request, approval, terms, opener=None, policy=None, resolver=None,
                     run_policy=None, run_policy_approval=None):
    from run_state import digest, private_path

    repo = Path(repo).resolve()
    request = private_path(repo, request)
    output = private_path(repo, output)
    require_private(repo, [request, output])
    raw = request.read_bytes()
    payload = json.loads(raw)
    usage_path, usage, spend = None, None, (0, 0)
    if run_policy is not None:
        usage_path, usage, spend = load_run_policy(repo, run_policy, run_policy_approval, payload)
    elif digest(raw) != approval:
        raise ValueError("outbound request does not match its approved bytes")

    def spent():
        if usage_path is not None:
            record_usage(usage_path, usage, spend)

    if isinstance(payload, dict):
        if set(payload) != {"web_search"}:
            raise ValueError("unknown outbound request shape")
        if output.exists():
            raise ValueError("search results path already exists")
        # Checked against max_searches here; save_search counts it once its results are saved.
        return {"web_search": validate_search(payload["web_search"], terms)}
    if isinstance(payload, list):
        if output.exists():
            raise FileExistsError(str(output))
        result = capture_batch(payload, output, terms, opener, policy, resolver)
        spent()
        return result
    url = validate_outbound(payload, terms, policy if policy is not None or urlsplit(payload).hostname in PUBLIC_ROUTES
                            else load_policy())
    capture = output.open("xb")
    try:
        with capture:
            body = fetch_outbound(url, terms, opener, policy, resolver)
            capture.write(body)
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    spent()
    return len(body)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check researcher queries against the research do-not-use list."
    )
    parser.add_argument("--terms", required=True)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--results", nargs="+")
    operation.add_argument("--request", help='local JSON file: one HTTPS URL, a list of them, or {"web_search": "<query>"}')
    operation.add_argument("--preflight", nargs="+", help="URLs of user-named sources to check without fetching them")
    parser.add_argument("--out", help="new local response path (a folder for a batch)")
    parser.add_argument("--repo", help="repo whose excluded spec or review folder holds the request and response")
    parser.add_argument("--approved-sha256", help="SHA-256 of the explicitly approved request file")
    parser.add_argument("--policy", help="approved run policy (policy.json) used instead of per-request approval")
    parser.add_argument("--policy-sha256", help="SHA-256 of the explicitly approved run policy")
    parser.add_argument("--save-search", metavar="HOST_OUTPUT",
                        help="with --request (an approved web search), save the host tool's output file as a batch")
    parser.add_argument("--config", help="config.json for blocked hosts and private domains (default: the skill's)")
    args = parser.parse_args(argv)
    try:
        terms = read_terms(args.terms)
    except (OSError, ValueError):
        print(json.dumps({"error": "local terms file unavailable"}))
        return 2
    if args.preflight:
        session = Session(terms, load_policy(args.config))
        clean = True
        for url in args.preflight:
            try:
                session.preflight(url.split("#", 1)[0])
                print(json.dumps({"url": url, "status": "ok"}))
            except (ValueError, OSError, HTTPError, URLError) as exc:
                clean = False
                print(json.dumps({"url": url, "status": "refused", "reason": str(exc)[:200]}))
        return 0 if clean else 1
    if args.request and args.save_search:
        if not args.out or not args.repo:
            parser.error("--save-search requires --request, --repo and --out")
        if not (args.approved_sha256 or (args.policy and args.policy_sha256)):
            parser.error("--save-search requires --approved-sha256 (or --policy with --policy-sha256)")
        try:
            result = save_search(args.repo, args.out, args.request, args.save_search, terms,
                                 approval=args.approved_sha256, run_policy=args.policy,
                                 run_policy_approval=args.policy_sha256)
        except (ValueError, OSError) as exc:
            print(json.dumps({"status": "unavailable", "reason": f"{type(exc).__name__}: {exc}"[:300]}))
            return 2
        print(json.dumps({"status": "search_saved", **result, "index": str(Path(args.out) / "index.json")}))
        return 0
    if args.request:
        approved = args.approved_sha256 or (args.policy and args.policy_sha256)
        if not args.out or not args.repo or not approved:
            parser.error("--request requires --repo, --out and --approved-sha256 (or --policy with --policy-sha256)")
        try:
            policy = load_policy(args.config)
            result = capture_outbound(args.repo, args.out, args.request, args.approved_sha256, terms, policy=policy,
                                      run_policy=args.policy, run_policy_approval=args.policy_sha256)
        except (ValueError, OSError, RuntimeError, HTTPError, URLError) as exc:
            print(json.dumps({"status": "unavailable", "reason": f"{type(exc).__name__}: {exc}"[:300]}))
            return 2
        if isinstance(result, dict) and "web_search" in result:
            print(json.dumps({"status": "search_approved", "query": result["web_search"], "out": args.out}))
        elif isinstance(result, dict):
            print(json.dumps({"status": "captured", **result, "index": str(Path(args.out) / "index.json")}))
        else:
            print(json.dumps({"status": "captured", "bytes": result}))
        return 0
    files = [check_file(path, terms) for path in args.results]
    print(json.dumps({"files": files}, indent=2))
    if any(f["error"] for f in files):
        return 2
    if any(f["hits"] for f in files):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
