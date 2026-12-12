"""The few GitHub API calls of `redemoinho publish`. No redirect, no proxy, no token in any message."""
import json
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode

API = "https://api.github.com"
PASSING = ("success", "neutral", "skipped")


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(f"HTTP {status}: {message}" if status else message)
        self.status = status


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class GitHub:
    def __init__(self, token):
        self._token = token
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())

    def request(self, method, path, body=None):
        request = urllib.request.Request(
            API + path, method=method, data=None if body is None else json.dumps(body).encode(),
            headers={"Accept": "application/vnd.github+json", "User-Agent": "redemoinho-publish",
                     "Authorization": f"Bearer {self._token}"})
        try:
            with self._opener.open(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            try:
                document = json.load(error)
                details = [str(item.get("message", "")) for item in document.get("errors") or []
                           if isinstance(item, dict)]
                message = "; ".join([str(document.get("message", "")), *filter(None, details)])
            except ValueError:
                message = str(error.reason)
            raise ApiError(error.code, message)
        except (OSError, ValueError) as error:
            raise ApiError(0, str(getattr(error, "reason", error)))


def repo_path(remote):
    return f"/repos/{remote.owner}/{remote.name}"


def repository(api, remote):
    return api.request("GET", repo_path(remote))


def open_pull(api, remote, branch, base):
    query = urlencode({"state": "open", "head": f"{remote.owner}:{branch}", "base": base})
    found = api.request("GET", f"{repo_path(remote)}/pulls?{query}")
    return found[0] if found else None


def create_pull(api, remote, branch, base, title, body):
    return api.request("POST", f"{repo_path(remote)}/pulls",
                       {"title": title, "head": branch, "base": base, "body": body})


def unprotected(api, remote, branch):
    """True when the branch has neither classic protection nor a ruleset."""
    name = quote(branch, safe="")
    if api.request("GET", f"{repo_path(remote)}/branches/{name}").get("protected"):
        return False
    return not api.request("GET", f"{repo_path(remote)}/rules/branches/{name}")


def _pages(api, path, key):
    for page in range(1, 11):
        document = api.request("GET", f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        yield from document[key]
        if len(document[key]) < 100:
            return


def _state(status, conclusion):
    if status != "completed":
        return "pending"
    return "pass" if conclusion in PASSING else "fail"


def checks(api, remote, sha):
    """[(name, pending|pass|fail)] of a commit: check runs (or workflow runs) plus commit statuses."""
    base = repo_path(remote)
    try:
        runs = list(_pages(api, f"{base}/commits/{sha}/check-runs", "check_runs"))
    except ApiError as error:
        if error.status != 403:           # a fine-grained token may only read the workflow runs
            raise
        runs = list(_pages(api, f"{base}/actions/runs?head_sha={sha}", "workflow_runs"))
    found = [(run["name"], _state(run["status"], run["conclusion"])) for run in runs]
    for item in api.request("GET", f"{base}/commits/{sha}/status?per_page=100")["statuses"]:
        state = {"success": "pass", "pending": "pending"}.get(item["state"], "fail")
        found.append((item["context"], state))
    return sorted(found)
