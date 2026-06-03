-- Virtuoso isql bulk-load batch for PrimeKG v2.1.
--
-- Mount layout (defined in ../../docker-compose.dev.yml):
--   host:./data/raw         <-> container:/data/raw   (read-only)
--   host:./scripts/virtuoso <-> container:/scripts    (read-only)
--
-- Prerequisite: /data/raw must be in Virtuoso's DirsAllowed list (already
-- set via VIRT_Parameters_DirsAllowed in docker-compose.dev.yml).
--
-- Usage (PowerShell or any shell — file-as-arg form):
--   docker exec gbrag-virtuoso isql 1111 dba dba /scripts/load_primekg.sql
--
-- The script:
--   1. Registers primekg.ttl with the bulk-load queue under graph
--      <http://gbrag/primekg>.
--   2. Runs the loader.
--   3. Flushes + prints a triple count (expect ~4 M edges + ~129 k
--      rdf:type + ~129 k labels ≈ 4.2 M triples).

ld_dir('/data/raw/primekg', 'primekg.ttl', 'http://gbrag/primekg');
rdf_loader_run();
checkpoint;
SPARQL
  SELECT (COUNT(*) AS ?n_triples)
  WHERE { GRAPH <http://gbrag/primekg> { ?s ?p ?o } };
