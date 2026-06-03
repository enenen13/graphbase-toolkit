-- Virtuoso isql bulk-load batch for Hetionet v1.0.
--
-- Mount layout (defined in ../../docker-compose.dev.yml):
--   host:./data/raw         <-> container:/data/raw   (read-only)
--   host:./scripts/virtuoso <-> container:/scripts    (read-only)
--
-- Prerequisite: /data/raw must be in Virtuoso's DirsAllowed list (set via
-- VIRT_Parameters_DirsAllowed in docker-compose.dev.yml). If you just edited
-- that file, restart the container before running this script:
--   docker compose -f docker-compose.dev.yml down
--   docker compose -f docker-compose.dev.yml up -d virtuoso
--
-- Usage (PowerShell or any shell — file-as-arg form, no stdin redirect):
--   docker exec gbrag-virtuoso isql 1111 dba dba /scripts/load_hetionet.sql
--
-- (Virtuoso's isql takes positional arguments — host:port, user, pwd, script —
-- not GNU-style -U / -P flags. The host defaults to localhost when only a
-- port number is given.)
--
-- The script:
--   1. Registers hetionet.ttl with the bulk-load queue under named graph
--      <http://gbrag/hetionet>.
--   2. Runs the loader (single-threaded; Hetionet is small).
--   3. Flushes to disk and prints a triple count so you can verify the load
--      worked (~2.34 M total = 2.25 M edges + 47 k rdf:type + 47 k labels).

ld_dir('/data/raw/hetionet', 'hetionet.ttl', 'http://gbrag/hetionet');
rdf_loader_run();
checkpoint;
SPARQL
  SELECT (COUNT(*) AS ?n_triples)
  WHERE { GRAPH <http://gbrag/hetionet> { ?s ?p ?o } };
