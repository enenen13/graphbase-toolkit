# Data format

All loaders in this project produce or consume one canonical shape. New
benchmark adapters (WebQSP, GrailQA, KQA Pro, GrailQAbility, custom KGs) must
emit this format; everything downstream operates on it.

## File-level layout

```
data/
├── raw/                       # original benchmark dumps (gitignored)
├── processed/<dataset>/       # canonical format, ready to load
│   ├── train.jsonl   (or train.parquet)
│   ├── val.jsonl
│   ├── test.jsonl
│   └── ontology.json
├── synthetic/                 # generator outputs
└── splits/                    # only when not embedded in the dataset
```

## Per-line schema (`*.jsonl`)

One JSON object per line, no nesting beyond what is shown.

```json
{
  "id": "wqsp_train_0001",
  "utterance": "What films did Quentin Tarantino direct?",
  "graph": {
    "nodes": [
      {"id": "?film", "kind": "variable", "label": null, "datatype": null, "metadata": {}},
      {"id": "e:tarantino", "kind": "entity", "label": "Quentin Tarantino",
       "datatype": null, "metadata": {"types": ["Person"]}}
    ],
    "edges": [
      {"src": "e:tarantino", "dst": "?film", "relation": "p:directed",
       "inverse": false, "metadata": {}}
    ],
    "target": "?film",
    "filters": [],
    "metadata": {"template": "films_directed_by"}
  }
}
```

### Field reference

| Field | Type | Notes |
|---|---|---|
| `id` | str (optional) | Stable identifier for reproducibility. Loaders fall back to line index. |
| `utterance` | str | Natural-language question. Required. |
| `graph.nodes[*].id` | str | Unique within the graph. Convention: `e:<entity>` for entities, `?<name>` for variables, `t:<type>` for classes. |
| `graph.nodes[*].kind` | enum | One of `entity`, `variable`, `literal`, `class`, `aggregate`. |
| `graph.nodes[*].label` | str \| null | Optional human-readable label. |
| `graph.nodes[*].datatype` | str \| null | For literals; XSD URI or short name. |
| `graph.nodes[*].metadata.types` | list[str] | Entity/variable type constraints (ontology type IRIs). |
| `graph.edges[*].src` / `dst` | str | Must reference a node id in the same graph. |
| `graph.edges[*].relation` | str | Property IRI / CURIE. |
| `graph.edges[*].inverse` | bool | True for `^p` SPARQL inverse-paths. |
| `graph.target` | str | The answer-variable node id. Must exist in `nodes`. |
| `graph.filters` | list[object] | Each `{ "sparql": "<raw FILTER body>" }`. Loaders pass them through verbatim. |
| `graph.metadata` | object | Free-form (template name, source split, perturbation label, …). |

The dataclasses in [`src/graphbase_rag/data/query_graph.py`](../src/graphbase_rag/data/query_graph.py)
expose `to_dict` / `from_dict` for exact round-trip.

## Ontology format (`ontology.json`)

```json
{
  "types": {
    "Person":   {"iri": "Person",   "label": null, "parents": []},
    "Director": {"iri": "Director", "label": null, "parents": ["Person"]}
  },
  "properties": {
    "p:directed": {
      "iri": "p:directed",
      "domain": ["Person"],
      "range":  ["Film"],
      "functional": false,
      "inverse_functional": false,
      "label": null
    }
  }
}
```

`Ontology.save` / `Ontology.load` in
[`src/graphbase_rag/schema/ontology.py`](../src/graphbase_rag/schema/ontology.py)
round-trip this format. The validator reads
`properties[*].{domain, range, functional}` for the schema checks.

## Parquet (for ABCI / large datasets)

When a corpus exceeds ~100 k queries — and especially on Lustre filesystems
like ABCI's where per-file metadata is the bottleneck — use parquet. The same
schema applies; only the on-disk representation changes:

| jsonl column | parquet column | type |
|---|---|---|
| `id` | `id` | string |
| `utterance` | `utterance` | string |
| `graph` | `graph_json` | string (serialised JSON of the `graph` field) |

Keep `graph` as a single JSON-encoded string column rather than flattening
into nested arrow structs: it preserves the canonical (de)serialisation path
and avoids schema drift when a future field is added to `Node` / `Edge`.

## Writing a new loader

1. Implement `__iter__(self) -> Iterator[tuple[str, QueryGraph]]` (see
   [`loaders.py`](../src/graphbase_rag/data/loaders.py)).
2. Add fixtures in `tests/` and verify round-trip via
   `write_jsonl_graphs` → `JsonlQueryGraphLoader`.
3. Document the source-format → canonical mapping in this file (one paragraph
   per dataset).

## Conventions

- Prefer **stable, content-addressable** node ids (entity IRI suffixes) over
  positional `?x1, ?x2` so attribution outputs are diffable across runs.
- Variable ids start with `?`. Anything else is treated as a CURIE / IRI.
- `relation` must match an entry in `ontology.properties` for the schema
  validator to accept it — otherwise it raises `UNKNOWN_RELATION` (severity 2.0).
- `filters[*].sparql` is **trusted input**; sanitise before persisting if it
  ever originates from a user-facing tool.
