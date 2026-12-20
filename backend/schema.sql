CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS advisories (id text PRIMARY KEY, metadata jsonb NOT NULL, embedding vector(128) NOT NULL);
