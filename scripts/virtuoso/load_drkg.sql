-- Virtuoso isql bulk-load batch for DRKG (Drug Repurposing Knowledge Graph).
--
-- Mount layout: same as load_hetionet.sql; see that file's header for the
-- DirsAllowed prerequisite and PowerShell invocation pattern.
--
-- Usage:
--   docker exec gbrag-virtuoso isql 1111 dba dba /scripts/load_drkg.sql
--
-- The script:
--   1. Registers drkg.ttl with the bulk-load queue under named graph
--      <http://gbrag/drkg>.
--   2. Runs the loader.
--   3. Flushes to disk and prints a triple count
--      (~5.97 M total = 5.87 M edges + ~97 k rdf:type).

ld_dir('/data/raw/drkg', 'drkg.ttl', 'http://gbrag/drkg');
rdf_loader_run();
checkpoint;
SPARQL
  SELECT (COUNT(*) AS ?n_triples)
  WHERE { GRAPH <http://gbrag/drkg> { ?s ?p ?o } };
