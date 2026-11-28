import json
import unicodedata
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def entries():
    return json.loads((Path(__file__).resolve().parents[1] / "data" / "aquaculture_guidelines.json").read_text(encoding="utf-8"))


def compact(value):
    return "".join(char for char in unicodedata.normalize("NFKC", value).casefold() if char.isalnum())


def search(query, limit=2):
    from app.database.repository import saved_documents
    normalized = compact(query)
    def score(entry):
        topic = compact(entry["topic"].split()[0])
        return sum(len(term) ** 2 for term in map(compact, entry["keywords"]) if term and term in normalized) + (len(topic) ** 2 if topic in normalized else 0)
    local = entries()
    stored = {item["id"]: item for item in saved_documents() or []}
    ranked = sorted((stored.get(item["id"], item) for item in local), key=score, reverse=True)
    return [entry for entry in ranked if score(entry) > 0][:limit]
