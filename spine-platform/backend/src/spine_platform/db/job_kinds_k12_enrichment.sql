-- Allow the K-12 generation and enrichment job kinds on the durable queue (migration 0018).
ALTER TABLE job_queue DROP CONSTRAINT job_queue_kind_check;
ALTER TABLE job_queue ADD CONSTRAINT job_queue_kind_check
  CHECK (kind IN ('CRAWL_SOURCE', 'GENERATE_SPINE', 'GENERATE_K12', 'ENRICH_SPINE'));
