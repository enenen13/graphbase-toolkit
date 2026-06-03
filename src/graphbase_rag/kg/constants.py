"""Shared constants for the KG layer (kept module-tiny to avoid circular imports)."""
from __future__ import annotations

# IRI base for our string-based ids (entities, relations, types).
# Real KGs (Freebase ns:, Wikidata wd:) override the converter's prefix map.
GBRAG_NS = "urn:graphbase:"
