-- Virtuoso isql bulk-load batch for OpenBioLink HQ_DIR.
--
-- Mount layout: same as load_hetionet.sql; see that file's header for the
-- DirsAllowed prerequisite and PowerShell invocation pattern.
--
-- Usage:
--   docker exec gbrag-virtuoso isql 1111 dba dba /scripts/load_openbiolink.sql
--
-- The script:
--   1. Registers openbiolink.ttl with the bulk-load queue under named graph
--      <http://gbrag/openbiolink>.
--   2. Runs the loader.
--   3. Flushes to disk and prints a triple count
--      (HQ release: ~184 k rdf:type + ~4.77 M edges ≈ 4.95 M total).

ld_dir('/data/raw/openbiolink', 'openbiolink.ttl', 'http://gbrag/openbiolink');
rdf_loader_run();
checkpoint;
SPARQL
  SELECT (COUNT(*) AS ?n_triples)
  WHERE { GRAPH <http://gbrag/openbiolink> { ?s ?p ?o } };
