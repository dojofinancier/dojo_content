# SEO Article Generation Workflow

A comprehensive guide to the SEO Article generation system for CCVM and NEGP courses.

## Overview

This workflow generates SEO-optimized articles from course topics using:
- **Supabase pgvector**: For semantic search of course content
- **GPT-5-mini**: For cost-effective content generation
- **Existing course content**: Deep dive topics, fill-in-blank concepts as article seeds

## Architecture

```
Layer 1: Directives     → core/directives/articles/
Layer 2: Orchestration  → core/execution/seo_articles/generate_article_batch.py
Layer 3: Execution      → core/execution/seo_articles/*.py
```

## Quick Start

### Prerequisites

1. **Environment Variables** (`.env` file):
```bash
OPENAI_API_KEY=sk-...
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your_service_role_key
```

2. **Supabase Already Indexed**: Your courses are already indexed from deep dive/fill-in-blank generation. No additional setup needed.

3. **Database Schema**: Create the `seo_articles` table (see schema below).

### Generate Articles (Complete Workflow)

```bash
# Phase 0: Extract topics
python core/execution/seo_articles/extract_topics.py --course ccvm_2

# Phase 1: Generate articles from CSV
python core/execution/seo_articles/generate_articles.py --course ccvm_2 --limit 10  # Test with 10
python core/execution/seo_articles/generate_articles.py --course ccvm_2  # Generate all

# Phase 2: Upload to database
python core/execution/seo_articles/upload_articles.py --course ccvm_2 --market professionals
```

---

## Complete Workflow

**Note**: This workflow matches the actual process used for CCVM_1 and CCVM_2.

### Phase 0: Topic Extraction

**Script**: `core/execution/seo_articles/extract_topics.py`

**Purpose**: Extract article topics from existing course content

**Sources**:
1. Deep dive question topics (`courses/{course}/output/deep_dive/*.csv`)
2. Fill-in-blank concept keywords (future enhancement)
3. Module titles and key concepts

**Process**:
```python
# Extract unique topics from deep dive CSVs
topics = []
for csv_file in deep_dive_files:
    df = pd.read_csv(csv_file)
    for _, row in df.iterrows():
        topic = row['Topic']
        if topic not in seen_topics:
            topics.append({
                'title': f"Comprendre {topic} : Guide Complet",
                'target_keyword': topic,
                'source': 'deep_dive',
                'course': course,
                'module': extract_module_num(row['Module'])
            })
```

**Output**: `topics_{course}.csv` saved to `courses/{course}/output/seo_articles/topics_{course}.csv`

**Columns**: title, slug, target_keyword, course, module

**Usage**:
```bash
python core/execution/seo_articles/extract_topics.py --course ccvm_2
python core/execution/seo_articles/extract_topics.py --course negp
```

### Phase 1: Content Generation (from CSV)

**Script**: `core/execution/seo_articles/generate_articles.py`

**Purpose**: Generate full SEO articles using Supabase context + GPT-5-mini

**Input**: Reads from `topics_{course}.csv` file (created in Phase 0)

**Process**:

1. **Load Topics from CSV**:
   - Reads `courses/{course}/output/seo_articles/topics_{course}.csv`
   - Supports resume functionality (skips already generated articles)

2. **Query Supabase for Context**:
   - Generate embedding for target keyword
   - Retrieve top 5-7 relevant chunks from course using semantic search
   - Filter by module if specified

3. **Generate Article**:
   - Single-pass generation with comprehensive prompt
   - Includes: H1, content, meta description, excerpt, tags
   - Target: 1,500-2,000 words
   - Uses GPT-5-mini for cost-effectiveness

4. **Extract Metadata**:
   - Word count
   - H2/H3 counts
   - Keyword density

5. **Save to JSON File**:
   - Saves to `articles_{course}.json` in output directory
   - Incremental saves every 5 articles (checkpoint system)
   - Tracks token usage and cost in real-time

**Output**: `courses/{course}/output/seo_articles/articles_{course}.json`

**Usage**:
```bash
# Generate 10 articles (test)
python core/execution/seo_articles/generate_articles.py --course negp --limit 10

# Generate all articles
python core/execution/seo_articles/generate_articles.py --course negp

# Resume from last checkpoint (automatic)
python core/execution/seo_articles/generate_articles.py --course negp
```

**Features**:
- **Lock file mechanism**: Prevents concurrent runs (saves costs)
  - Creates `.generate_articles_{course}.lock` file
  - Checks if process is still running before starting
  - Automatically removes lock on exit
- **Real-time cost and token usage display**: Shows progress and costs as articles are generated
- **Automatic resume from checkpoints**: Saves every 5 articles, resumes from last saved point
- **Detailed cost logging**: Saves complete API call log to JSON file
- **Incremental saving**: Progress saved to `articles_{course}.json` every 5 articles
- **Clear completion notification**: 
  - Prominent visual completion message with timestamps
  - System beep notification (Windows)
  - Completion marker file created (`.generation_complete_{course}_{timestamp}.txt`)
  - All output flushed immediately for visibility

**Check Status**:
```bash
# Check if generation is complete or still running
python core/execution/seo_articles/check_generation_status.py --course negp
```

### Phase 2: Article Upload to Database

**Script**: `core/execution/seo_articles/upload_articles.py`

**Purpose**: Upload generated articles from JSON to Supabase `seo_articles` table

**Input**: `articles_{course}.json` file (created in Phase 1)

**Process**:
1. Read articles from JSON file
2. Generate SEO-friendly slugs (NFD normalization for accents)
3. Prepare database records with all metadata
4. Set `target_market` (investors, founders, or professionals)
5. Insert new articles or update existing ones (upsert mode)
6. Set `status='generated'` and `published=False`

**Slug Generation**:
```python
import unicodedata
import re

def generate_slug(title: str) -> str:
    slug = unicodedata.normalize('NFD', title)
    slug = ''.join(c for c in slug if unicodedata.category(c) != 'Mn')
    slug = slug.lower()
    slug = re.sub(r'[^a-z0-9]+', '-', slug)
    slug = re.sub(r'^-+|-+$', '', slug)
    return slug[:100]
```

**Usage**:
```bash
# Upload CCVM articles (tagged as professionals)
python core/execution/seo_articles/upload_articles.py --course ccvm_1 --market professionals
python core/execution/seo_articles/upload_articles.py --course ccvm_2 --market professionals

# Upload NEGP articles (tagged as professionals)
python core/execution/seo_articles/upload_articles.py --course negp --market professionals
```

**Output**: Articles in `seo_articles` table with:
- `status='generated'`
- `target_market` set appropriately
- `published=False` (ready for validation/enrichment)

**API Parameters**:
```python
response = client.chat.completions.create(
    model="gpt-5-mini",
    messages=[
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ],
    max_tokens=4000,  # Sufficient for 2000-word article
    temperature=0.7   # Balance creativity and consistency
)
```

**Prompt Template**: `core/prompts/seo_articles/generate_article.txt`

**Cost Tracking**:
- Real-time token usage displayed during generation
- Detailed cost log saved to `cost_log_{course}_{timestamp}.json`
- Per-article statistics printed at completion
- Average cost per article: ~$0.0109 (actual measurement)

### Phase 3: Validation

**Script**: `core/execution/seo_articles/validate_articles.py`

**Purpose**: Validate article quality (rule-based, no AI cost)

**Checks**:
1. Word count >= 1,000 (warning if < 1,500)
2. H2 sections >= 5
3. H3 sections >= H2 count
4. Meta description 120-165 characters
5. H1 present
6. Target keyword in content
7. No placeholder text

**Output**:
- Valid articles: `status='validated'`
- Invalid articles: `status='failed'` with `validation_feedback`

### Phase 4a: Internal Links

**Script**: `core/execution/seo_articles/add_internal_links.py`

**Purpose**: Add contextual internal links (programmatic, no AI)

**Algorithm**:
1. Load all published/validated articles
2. For each article, find keyword matches in content
3. Replace first occurrence with markdown link
4. Limit to 5 internal links per article

**Example**:
```python
# Original: "Les actions privilégiées offrent..."
# After: "Les [actions privilégiées](/articles/actions-privilegiees) offrent..."
```

### Phase 4b: Related Articles

**Script**: `core/execution/seo_articles/add_related_articles.py`

**Purpose**: Find 5 related articles using embedding similarity

**Process**:
1. Generate embedding for article title
2. Query Supabase for 5 nearest articles (excluding self)
3. Update `related_articles` UUID array

**Query**:
```sql
SELECT id, title, slug
FROM seo_articles
WHERE id != $1
ORDER BY title_embedding <=> $2
LIMIT 5;
```

### Phase 5: Publishing

**Script**: `core/execution/seo_articles/publish_articles.py`

**Purpose**: Publish validated articles

**Process**:
1. Check all required fields populated
2. Update `published=true`, `status='published'`
3. Set `published_at` timestamp
4. Set `is_indexable=true`

---

## Database Schema

```sql
CREATE TABLE seo_articles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    
    -- Identification
    slug TEXT UNIQUE NOT NULL,
    course TEXT NOT NULL,
    source_module INTEGER,
    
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
    
    -- Links
    internal_links JSONB DEFAULT '[]',
    related_articles UUID[] DEFAULT '{}',
    
    -- Metrics
    word_count INTEGER,
    
    -- Status
    status TEXT DEFAULT 'topic_ready',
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
    tokens_used JSONB DEFAULT '{}',
    
    -- Embedding for related articles
    title_embedding vector(1536)
);

-- Indexes
CREATE INDEX idx_seo_articles_slug ON seo_articles(slug);
CREATE INDEX idx_seo_articles_course ON seo_articles(course);
CREATE INDEX idx_seo_articles_status ON seo_articles(status);
CREATE INDEX idx_seo_articles_published ON seo_articles(published);
CREATE INDEX idx_seo_articles_embedding ON seo_articles 
    USING ivfflat (title_embedding vector_cosine_ops) WITH (lists = 100);
```

---

## Cost Tracking

**Utility**: `core/execution/seo_articles/cost_tracker.py`

### OpenAI Pricing (January 2026)

| Model | Input (per 1M) | Output (per 1M) |
|-------|----------------|-----------------|
| gpt-5-nano | $0.05 | $0.40 |
| gpt-5-mini | $0.25 | $2.00 |
| text-embedding-3-small | $0.02 | N/A |

### Actual Per-Article Cost (Measured)

Based on actual generation runs for CCVM_1 and CCVM_2:

| Task | Model | Input Tokens | Output Tokens | Cost |
|------|-------|--------------|---------------|------|
| Context retrieval | embedding | ~500 | - | $0.00001 |
| Full article | gpt-5-mini | ~3,500 | ~4,600 | $0.0109 |
| **Total** | | | | **~$0.0109** |

**Key Findings**:
- Output tokens are higher than initially estimated (~4,600 vs ~3,000)
- French text tokenization is more complex (1.8-2.5 tokens per word)
- Average cost per article: **$0.0109** (actual measurement)

**For 100 Articles**: 
- Actual cost: ~$1.09
- For 300 articles: ~$3.27

**Cost Tracking Features**:
- Real-time token usage displayed during generation
- Detailed cost logs saved to `cost_log_{course}_{timestamp}.json`
- Per-article statistics printed at completion
- Lock file mechanism prevents duplicate runs (cost protection)

---

## Prompt Templates

### Location: `core/prompts/seo_articles/`

1. **generate_article.txt**: Main generation prompt
2. **validate_article.txt**: AI validation (edge cases only)

### Key Prompt Elements

**System Prompt**:
```
Tu es un expert en finance canadienne et en création de contenu SEO. 
Tu écris pour un site éducatif ciblant les professionnels préparant 
les examens CCVM et NEGP.
```

**Content Requirements**:
- Word count: 1,500-2,000
- Structure: H1 + 8-12 H2 + H3 subsections
- Tone: Professional but accessible, tutoiement
- Language: French Canadian
- No unnecessary geographic references

---

## File Structure

```
core/
├── execution/
│   └── seo_articles/
│       ├── __init__.py
│       ├── extract_topics.py          # Phase 0: Extract topics from deep dives
│       ├── generate_articles.py       # Phase 1: Generate articles from CSV
│       ├── upload_articles.py         # Phase 2: Upload articles to database
│       ├── validate_articles.py       # Phase 3: Validate articles (future)
│       ├── add_internal_links.py       # Phase 4a: Add internal links (future)
│       ├── add_related_articles.py    # Phase 4b: Add related articles (future)
│       ├── publish_articles.py        # Phase 5: Publish articles (future)
│       ├── cost_tracker.py            # Cost tracking utility
│       └── generate_article_batch.py  # Alternative orchestrator (not used in current workflow)
├── directives/
│   └── articles/
│       ├── WORKFLOW.md  # This file
│       └── SEO_CONTENT_STRATEGY_CCVM_NEGP.md
└── prompts/
    └── seo_articles/
        ├── generate_article.txt
        └── validate_article.txt

courses/
└── {course}/
    └── output/
        └── seo_articles/
            ├── topics_{course}.csv           # Phase 0 output
            ├── articles_{course}.json         # Phase 1 output
            ├── cost_log_{course}_{timestamp}.json  # Cost tracking logs
            └── .generate_articles_{course}.lock    # Lock file (prevents concurrent runs)
```

---

## Troubleshooting

### Common Issues

1. **"No chunks found for topic"**
   - Verify Supabase `chunks` table has data
   - Check course name matches exactly
   - Try broader keyword for embedding search

2. **"Article too short"**
   - Increase `max_tokens` in API call
   - Adjust prompt to emphasize word count
   - Provide more context chunks

3. **"Slug mismatch"**
   - Verify NFD normalization in slug generation
   - Use fuzzy matching for recovery

4. **"Rate limit exceeded"**
   - Add delays between API calls (1-2 seconds)
   - Reduce batch size
   - Implement exponential backoff

### Debugging

**Check intermediate outputs**:
```bash
# View generation status
psql -c "SELECT status, COUNT(*) FROM seo_articles GROUP BY status"

# View failed articles
psql -c "SELECT slug, validation_feedback FROM seo_articles WHERE status='failed'"

# View cost summary
psql -c "SELECT SUM(generation_cost) FROM seo_articles WHERE course='ccvm_2'"
```

---

## Quality Checklist

### Before Publishing

- [ ] Word count > 1,000 for all articles
- [ ] H1 present in all articles
- [ ] Meta descriptions 120-165 chars
- [ ] No validation failures
- [ ] Internal links added (3-5 per article)
- [ ] Related articles assigned
- [ ] No duplicate slugs
- [ ] Slugs properly normalized

### After Publishing

- [ ] Generate sitemap
- [ ] Submit to search engines
- [ ] Monitor analytics
- [ ] Collect user feedback
- [ ] Iterate on underperforming articles

---

## Future Enhancements

- [ ] Support for multiple languages
- [ ] A/B testing different titles
- [ ] Automatic keyword research integration
- [ ] Content refresh scheduling
- [ ] Performance tracking dashboard
- [ ] Integration with analytics

---

*Last updated: 2026-01-14*
*Workflow updated to match actual process used for CCVM_1 and CCVM_2*
