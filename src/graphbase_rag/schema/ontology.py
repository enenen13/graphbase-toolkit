"""Minimal ontology model used by the schema validator.

We deliberately keep this independent of any specific KG (Freebase, Wikidata,
DBpedia) so that loaders for each KG can populate the same in-memory shape.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TypeDef:
    iri: str
    label: str | None = None
    parents: tuple[str, ...] = ()  # IRIs of supertypes

    def to_dict(self) -> dict[str, Any]:
        return {"iri": self.iri, "label": self.label, "parents": list(self.parents)}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> TypeDef:
        return cls(iri=d["iri"], label=d.get("label"), parents=tuple(d.get("parents", ())))


@dataclass(frozen=True)
class PropertyDef:
    iri: str
    domain: tuple[str, ...]   # allowed source-node types
    range: tuple[str, ...]    # allowed target-node types
    functional: bool = False  # at most one outgoing per subject
    inverse_functional: bool = False
    label: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "iri": self.iri,
            "domain": list(self.domain),
            "range": list(self.range),
            "functional": self.functional,
            "inverse_functional": self.inverse_functional,
            "label": self.label,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> PropertyDef:
        return cls(
            iri=d["iri"],
            domain=tuple(d.get("domain", ())),
            range=tuple(d.get("range", ())),
            functional=bool(d.get("functional", False)),
            inverse_functional=bool(d.get("inverse_functional", False)),
            label=d.get("label"),
        )


@dataclass
class Ontology:
    types: dict[str, TypeDef] = field(default_factory=dict)
    properties: dict[str, PropertyDef] = field(default_factory=dict)

    def is_subtype(self, child: str, parent: str) -> bool:
        if child == parent:
            return True
        seen: set[str] = set()
        stack = [child]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            td = self.types.get(cur)
            if td is None:
                continue
            if parent in td.parents:
                return True
            stack.extend(td.parents)
        return False

    def to_dict(self) -> dict[str, Any]:
        return {
            "types": {iri: td.to_dict() for iri, td in self.types.items()},
            "properties": {iri: pd.to_dict() for iri, pd in self.properties.items()},
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Ontology:
        return cls(
            types={iri: TypeDef.from_dict(v) for iri, v in d.get("types", {}).items()},
            properties={iri: PropertyDef.from_dict(v) for iri, v in d.get("properties", {}).items()},
        )

    def save(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> Ontology:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
