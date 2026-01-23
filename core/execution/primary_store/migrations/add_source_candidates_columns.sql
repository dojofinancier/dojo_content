-- Migration: Add missing columns to source_candidates table
-- Adds: query, component_scores, reliability_score, tier, status, scored_at

-- Add query column (text) to store the actual search query string
ALTER TABLE source_candidates 
ADD COLUMN IF NOT EXISTS query TEXT;

-- Add component_scores column (JSONB) to store scoring breakdown
ALTER TABLE source_candidates 
ADD COLUMN IF NOT EXISTS component_scores JSONB;

-- Add reliability_score column (NUMERIC) to store overall reliability score
ALTER TABLE source_candidates 
ADD COLUMN IF NOT EXISTS reliability_score NUMERIC(5,2);

-- Add tier column (TEXT) to store source tier (A, B, C)
ALTER TABLE source_candidates 
ADD COLUMN IF NOT EXISTS tier TEXT CHECK (tier IN ('A', 'B', 'C'));

-- Add status column (TEXT) to store candidate status
ALTER TABLE source_candidates 
ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'needs_review', 'rejected'));

-- Add scored_at column (TIMESTAMPTZ) to track when scoring was performed
ALTER TABLE source_candidates 
ADD COLUMN IF NOT EXISTS scored_at TIMESTAMPTZ;

-- Create index on query for faster lookups
CREATE INDEX IF NOT EXISTS idx_source_candidates_query ON source_candidates(query);

-- Create index on element_id and query for deduplication checks
CREATE INDEX IF NOT EXISTS idx_source_candidates_element_query ON source_candidates(element_id, query);

-- Create index on status for filtering
CREATE INDEX IF NOT EXISTS idx_source_candidates_status ON source_candidates(status);

-- Create index on tier for filtering
CREATE INDEX IF NOT EXISTS idx_source_candidates_tier ON source_candidates(tier);
