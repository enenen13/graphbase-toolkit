"""Monarch KG loader.

Monarch KG ships in KGX format — the same TSV layout as KG-COVID-19 — so
this module is a thin re-export of :class:`KGCOVIDLoader` under a name
that reflects the KG actually in use.

Source: https://data.monarchinitiative.org/monarch-kg/latest/
Paper:  Mungall et al., "The Monarch Initiative" (multiple, 2017+).
"""
from __future__ import annotations

from graphbase_rag.kg.kg_covid19 import (
    KGCOVIDEntity as MonarchEntity,
)
from graphbase_rag.kg.kg_covid19 import (
    KGCOVIDLoader as MonarchLoader,
)
from graphbase_rag.kg.kg_covid19 import (
    KGCOVIDTriple as MonarchTriple,
)

__all__ = ["MonarchEntity", "MonarchLoader", "MonarchTriple"]
