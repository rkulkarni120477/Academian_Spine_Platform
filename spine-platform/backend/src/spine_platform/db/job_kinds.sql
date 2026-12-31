-- Allow the generation job kind on the durable queue (migration 0010).
ALTER TABLE job_queue DROP CONSTRAINT job_queue_kind_check;
ALTER TABLE job_queue ADD CONSTRAINT job_queue_kind_check
  CHECK (kind IN ('CRAWL_SOURCE', 'GENERATE_SPINE'));
