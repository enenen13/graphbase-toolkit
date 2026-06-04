-- Virtuoso isql bulk-load batch for Monarch KG.
--
-- Replacement for KG-COVID-19 (offline as of mid-2026). Same KGX format,
-- broader Biolink coverage.
--
-- Usage:
--   docker exec gbrag-virtuoso isql 1111 dba dba /scripts/load_monarch.sql

ld_dir('/data/raw/monarch', 'monarch.ttl', 'http://gbrag/monarch');
rdf_loader_run();
checkpoint;
SPARQL
  SELECT (COUNT(*) AS ?n_triples)
  WHERE { GRAPH <http://gbrag/monarch> { ?s ?p ?o } };
