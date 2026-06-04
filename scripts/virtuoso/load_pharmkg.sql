-- Virtuoso isql bulk-load batch for PharmKG-180k.
--
-- Mount layout: same as load_hetionet.sql.
--
-- Usage:
--   docker exec gbrag-virtuoso isql 1111 dba dba /scripts/load_pharmkg.sql
--
-- Expected triple count: ~28 k rdf:type + ~180 k edges ≈ 208 k total.

ld_dir('/data/raw/pharmkg', 'pharmkg.ttl', 'http://gbrag/pharmkg');
rdf_loader_run();
checkpoint;
SPARQL
  SELECT (COUNT(*) AS ?n_triples)
  WHERE { GRAPH <http://gbrag/pharmkg> { ?s ?p ?o } };
