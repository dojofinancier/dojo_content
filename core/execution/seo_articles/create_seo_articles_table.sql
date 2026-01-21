-- SEO Articles Table Schema
-- Run this in Supabase SQL Editor to create the table

-- Create seo_articles table
CREATE TABLE IF NOT EXISTS seo_articles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    
    -- Identification
    slug TEXT UNIQUE NOT NULL,
    course TEXT NOT NULL,  -- 'ccvm_1', 'ccvm_2', or 'negp'
    source_module INTEGER,  -- Original module if applicable
    
    -- Content
    title TEXT NOT NULL,
    h1 TEXT,
    content TEXT,
    excerpt TEXT,
    meta_description TEXT,
    
    -- SEO
    target_keyword TEXT,
    secondary_keywords TEXT[] DEFAULT '{}',
    tags TEXT[] DEFAULT '{}',
    category TEXT,
    
    -- Metrics
    word_count INTEGER DEFAULT 0,
    
    -- Target Market (NEW)
    -- Valid values: 'investors', 'founders', 'professionals'
    target_market TEXT NOT NULL DEFAULT 'professionals',
    
    -- Status
    status TEXT DEFAULT 'generated',  -- topic_ready, generating, generated, validated, published, failed
    validation_score FLOAT,
    validation_feedback TEXT,
    
    -- Publishing
    published BOOLEAN DEFAULT FALSE,
    is_indexable BOOLEAN DEFAULT FALSE,
    published_at TIMESTAMPTZ,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Cost tracking
    generation_cost FLOAT DEFAULT 0,
    tokens_used JSONB DEFAULT '{}'
);

-- Add target_market column if it doesn't exist (for existing tables)
DO $$ 
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'seo_articles' AND column_name = 'target_market'
    ) THEN
        ALTER TABLE seo_articles ADD COLUMN target_market TEXT NOT NULL DEFAULT 'professionals';
    END IF;
END $$;

-- Create indexes for efficient querying
CREATE INDEX IF NOT EXISTS idx_seo_articles_slug ON seo_articles(slug);
CREATE INDEX IF NOT EXISTS idx_seo_articles_course ON seo_articles(course);
CREATE INDEX IF NOT EXISTS idx_seo_articles_status ON seo_articles(status);
CREATE INDEX IF NOT EXISTS idx_seo_articles_published ON seo_articles(published);
CREATE INDEX IF NOT EXISTS idx_seo_articles_category ON seo_articles(category);
CREATE INDEX IF NOT EXISTS idx_seo_articles_target_market ON seo_articles(target_market);

-- For related article search using embeddings (optional, add later if needed)
-- ALTER TABLE seo_articles ADD COLUMN title_embedding vector(1536);
-- CREATE INDEX idx_seo_articles_embedding ON seo_articles 
--     USING ivfflat (title_embedding vector_cosine_ops) WITH (lists = 100);

-- Add constraint for valid target_market values
ALTER TABLE seo_articles DROP CONSTRAINT IF EXISTS valid_target_market;
ALTER TABLE seo_articles ADD CONSTRAINT valid_target_market 
    CHECK (target_market IN ('investors', 'founders', 'professionals'));

-- Enable Row Level Security (optional, for production)
-- ALTER TABLE seo_articles ENABLE ROW LEVEL SECURITY;

-- Comment on columns for documentation
COMMENT ON TABLE seo_articles IS 'SEO-optimized articles generated from course content';
COMMENT ON COLUMN seo_articles.target_market IS 'Target audience: investors, founders, or professionals';
COMMENT ON COLUMN seo_articles.course IS 'Source course: ccvm_1, ccvm_2, or negp';
COMMENT ON COLUMN seo_articles.status IS 'Article status: topic_ready, generating, generated, validated, published, failed';
