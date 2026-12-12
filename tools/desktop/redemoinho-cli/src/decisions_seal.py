"""The two records of approval, and the instance settings that go with them.

The architect's reviews live in the instance (`instance/decisions/reviews.jsonl`): they are what
makes a decision theirs. The idealizer's seal is public (`docs/decisions/endorsements.jsonl`): it
only tells whoever copies the project which texts the idealizer approved, and decides nothing.

`config.json`, beside the ledger, has two switches, both off when absent: `idealizer` (approving
here also writes the public seal) and `require_approval` (only approved decisions reach an agent).
With an explicit ledger path, the settings and the seal are the files beside it.
"""
import json
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
REVIEWS = REPO_ROOT / "instance" / "decisions" / "reviews.jsonl"
ENDORSEMENTS = REPO_ROOT / "docs" / "decisions" / "endorsements.jsonl"


def _config_path(reviews_path):
    return Path(reviews_path or REVIEWS).parent / "config.json"


def _seal_path(reviews_path):
    return ENDORSEMENTS if reviews_path is None else Path(reviews_path).parent / "endorsements.jsonl"


def settings(reviews_path=None):
    """The two switches. A missing file means both off; a malformed one raises `ValueError`."""
    try:
        found = json.loads(_config_path(reviews_path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        found = {}
    return {name: found.get(name) is True for name in ("idealizer", "require_approval")}


def seals(reviews_path=None):
    """Decision id to the fingerprint of the text the idealizer approved."""
    try:
        text = _seal_path(reviews_path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    return {row["decision"]: row["fingerprint"] for row in rows}


def sync(reviews_path, decision, approved):
    """After a review by the idealizer, seal the approved text or drop the seal. Returns whether
    the decision ends up sealed; for anyone else nothing is written."""
    if not settings(reviews_path)["idealizer"]:
        return decision.endorsed
    found = seals(reviews_path)
    if approved:
        found[decision.id] = decision.fingerprint
    else:
        found.pop(decision.id, None)
    path = _seal_path(reviews_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".tmp")
    partial.write_text("".join(json.dumps({"decision": key, "fingerprint": found[key]}) + "\n"
                               for key in sorted(found)), encoding="utf-8")
    os.replace(partial, path)
    return approved
