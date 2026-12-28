"""Unicode-safe, auditable team-name normalization with explicit aliases."""
import json
import unicodedata

def normalize_team_name(name):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("team name must be a non-empty string")
    value = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", name).strip().casefold())
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.replace("&", " and ")
    return " ".join("".join(ch if ch.isalnum() else " " for ch in value).split())

class TeamNameResolver:
    def __init__(self, aliases=None):
        self.aliases = {}
        for canonical, names in (aliases or {}).items():
            self.add(canonical, names)
    @classmethod
    def from_json(cls, path):
        with open(path, encoding="utf-8") as handle:
            return cls(json.load(handle).get("teams", {}))
    def add(self, canonical, aliases=()):
        for name in [canonical, *aliases]:
            key = normalize_team_name(name)
            existing = self.aliases.get(key)
            if existing is not None and existing != canonical:
                raise ValueError(f"alias collision: {name!r} maps to both {existing!r} and {canonical!r}")
            self.aliases[key] = canonical
    def resolve(self, name):
        return self.aliases.get(normalize_team_name(name), name.strip())
    def audit_names(self, names):
        unresolved = sorted({name for name in names if normalize_team_name(name) not in self.aliases})
        return {"total_unique": len(set(names)), "unresolved": unresolved}
