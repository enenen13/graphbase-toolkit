-- Virtuoso isql bulk-load batch for BIOSNAP combined miners.
ld_dir('/data/raw/biosnap', 'biosnap.ttl', 'http://gbrag/biosnap');
rdf_loader_run();
checkpoint;
SPARQL
  SELECT (COUNT(*) AS ?n_triples)
  WHERE { GRAPH <http://gbrag/biosnap> { ?s ?p ?o } };
