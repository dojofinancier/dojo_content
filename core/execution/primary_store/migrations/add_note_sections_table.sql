-- Migration: Add note_sections table for storing individual note sections
-- This enables semantic search, easier retrieval, and better assessment of large notes
-- while keeping the full note in primary_store_notes.content_md

CREATE TABLE IF NOT EXISTS note_sections (
  section_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  element_id TEXT NOT NULL REFERENCES syllabus_elements(element_id) ON DELETE CASCADE,
  note_id UUID REFERENCES primary_store_notes(note_id) ON DELETE CASCADE,
  
  -- Section content
  section_header TEXT NOT NULL,
  section_content TEXT NOT NULL,
  section_index INTEGER NOT NULL,  -- Order within note (0-based)
  section_level INTEGER NOT NULL,   -- Markdown header level (1-6)
  section_path TEXT,                 -- Full path: "1. Introduction > 1.1 Overview"
  
  -- Embedding for semantic search
  embedding vector(1536),            -- OpenAI text-embedding-3-small
  token_count INTEGER,
  
  -- Metadata
  metadata JSONB DEFAULT '{}',       -- Contains: word_count, char_count, sub_points_covered, etc.
  
  -- Timestamps
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  
  UNIQUE(element_id, section_index)
);

-- Indexes for note_sections
CREATE INDEX IF NOT EXISTS idx_note_sections_element_id ON note_sections(element_id);
CREATE INDEX IF NOT EXISTS idx_note_sections_note_id ON note_sections(note_id);
CREATE INDEX IF NOT EXISTS idx_note_sections_section_index ON note_sections(element_id, section_index);
CREATE INDEX IF NOT EXISTS idx_note_sections_embedding ON note_sections USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Function to search note sections by semantic similarity
CREATE OR REPLACE FUNCTION match_note_sections(
  query_embedding vector(1536),
  match_element_id TEXT DEFAULT NULL,
  match_threshold FLOAT DEFAULT 0.7,
  match_count INT DEFAULT 10
)
RETURNS TABLE (
  section_id UUID,
  element_id TEXT,
  section_header TEXT,
  section_content TEXT,
  section_index INTEGER,
  section_level INTEGER,
  section_path TEXT,
  similarity_score FLOAT
)
LANGUAGE sql
AS $$
  SELECT 
    ns.section_id,
    ns.element_id,
    ns.section_header,
    ns.section_content,
    ns.section_index,
    ns.section_level,
    ns.section_path,
    1 - (ns.embedding <=> query_embedding) AS similarity_score
  FROM note_sections ns
  WHERE 
    (match_element_id IS NULL OR ns.element_id = match_element_id)
    AND ns.embedding IS NOT NULL
    AND 1 - (ns.embedding <=> query_embedding) > match_threshold
  ORDER BY ns.embedding <=> query_embedding
  LIMIT match_count;
$$;

COMMENT ON TABLE note_sections IS 'Individual sections of PrimaryStore notes, parsed from markdown headers. Enables semantic search and section-level assessment.';
COMMENT ON FUNCTION match_note_sections IS 'Semantic search for note sections. If match_element_id is provided, filters to that element only.';
