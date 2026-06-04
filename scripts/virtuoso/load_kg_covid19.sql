-- Virtuoso isql bulk-load batch for KG-COVID-19.
--
-- Mount layout: same as load_hetionet.sql.
--
-- Usage:
--   docker exec gbrag-virtuoso isql 1111 dba dba /scripts/load_kg_covid19.sql
--
-- Expected triple count: ~0.5 M rdf:type + ~24 M edges ≈ 24.5 M total.
-- Bulk-load runtime: 30-45 min in Virtuoso default config.

ld_dir('/data/raw/kg_covid19', 'kg_covid19.ttl', 'http://gbrag/kg_covid19');
rdf_loader_run();
checkpoint;
SPARQL
  SELECT (COUNT(*) AS ?n_triples)
  WHERE { GRAPH <http://gbrag/kg_covid19> { ?s ?p ?o } };
