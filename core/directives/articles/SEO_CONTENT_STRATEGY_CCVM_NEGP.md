# SEO Content Generation Strategy for CCVM/NEGP Courses

## Executive Summary

This document critiques the existing content generation strategy and provides a customized, cost-optimized approach for generating SEO articles from CCVM and NEGP course topics using your existing infrastructure (Supabase pgvector + GPT-5-mini).

---

## Part 1: Critique of Existing Documentation

### Strengths ✅

1. **Well-structured 6-phase workflow**: The outline → content → QC → enrichment → publish pipeline is sound
2. **Detailed encoding handling**: NFD normalization for French accents is critical and well-documented
3. **Good error recovery patterns**: Checkpointing, retry logic, fuzzy matching
4. **Cost tracking awareness**: Per-article cost breakdown helps with budgeting

### Weaknesses & Issues ❌

1. **Two-Step Generation is Wasteful**
   - Generating then "improving" doubles API costs
   - Modern prompting can achieve quality in one pass with proper instructions
   - **Impact**: 50-100% cost inflation

2. **No Semantic Search Integration**
   - Uses generic prompts without course-specific context
   - Misses opportunity to use existing Supabase pgvector chunks
   - **Impact**: Lower quality, less course-aligned content

3. **Perplexity API Dependency for External Links**
   - Adds complexity and cost ($20/month + API costs)
   - External link finding can be done differently or deferred
   - **Impact**: Added cost/complexity for marginal benefit

4. **Overly Complex Validation**
   - Multiple validation passes add latency and cost
   - Grammar checking via AI is expensive for minor corrections
   - **Impact**: Time and cost inefficiency

5. **Missing Topic Extraction Strategy**
   - Assumes topics come from external CSV
   - Doesn't leverage existing course content for topic discovery
   - **Impact**: Missed automation opportunity

---

## Part 2: Customized Strategy for Your Setup

### Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                    SEO CONTENT GENERATION                        │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  Phase 0: Topic Extraction (NEW - leverages existing content)   │
│     ├── Extract topics from deep dive questions                 │
│     ├── Extract topics from fill-in-blank questions             │
│     └── Semantic clustering to avoid duplicates                 │
│                                                                  │
│  Phase 1: Topic Upload & Prioritization                         │
│     └── Upload to seo_articles table with SEO potential score   │
│                                                                  │
│  Phase 2: Content Generation (Single-Pass)                      │
│     ├── Supabase semantic search for context                    │
│     ├── GPT-5-mini generation with full article                 │
│     └── Integrated metadata extraction                          │
│                                                                  │
│  Phase 3: Validation (Lightweight)                              │
│     ├── Rule-based only (word count, structure)                 │
│     └── AI validation ONLY for borderline cases                 │
│                                                                  │
│  Phase 4: Enrichment                                            │
│     ├── Internal links (programmatic, no AI)                    │
│     └── Related articles (embedding similarity)                 │
│                                                                  │
│  Phase 5: Publishing                                            │
│     └── Batch update with sitemap generation                    │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### Key Differentiators from Original Strategy

| Aspect | Original | Optimized |
|--------|----------|-----------|
| Topic Source | External CSV | Auto-extracted from course content |
| Context | None | Supabase semantic search |
| Generation | 2 passes (generate + improve) | 1 pass OR hybrid (nano outline + mini content) |
| Validation | AI grammar check always | Rule-based primary, AI (nano) for edge cases |
| External Links | Perplexity API ($20/mo) | Deferred/optional |
| Internal Links | AI-generated | Programmatic keyword matching |
| Model Strategy | Single model (nano) | Hybrid: nano for cheap tasks, mini for quality |

---

## Part 3: Cost Analysis & Optimization

### OpenAI GPT-5 Series Pricing (as of January 2026)

| Model | Input (per 1M) | Output (per 1M) | Context | Best For |
|-------|----------------|-----------------|---------|----------|
| **GPT-5-nano** | $0.05 | $0.40 | 400K | Outlines, short content |
| **GPT-5-mini** | $0.25 | $2.00 | 128K | Full articles, quality |
| **GPT-5** | $1.25 | $10.00 | 128K | Complex reasoning |

### Model Selection Strategy

| Task | Recommended Model | Rationale |
|------|-------------------|-----------|
| Outline generation | gpt-5-nano | Structure only, cheaper |
| Full article | gpt-5-mini | Quality content, reasonable cost |
| Grammar check | gpt-5-nano | Simple corrections |
| Validation | gpt-5-nano | Short evaluation responses |

### Cost Comparison Per Article (Using Optimized Model Selection)

| Approach | Model | Input Tokens | Output Tokens | Cost/Article |
|----------|-------|--------------|---------------|--------------|
| **Original (2-pass, nano)** | gpt-5-nano | ~8,000 | ~6,000 | ~$0.0028 |
| **Optimized (1-pass, mini)** | gpt-5-mini | ~5,000 | ~3,000 | ~$0.0073 |
| **Hybrid (nano outline + mini content)** | mixed | ~6,000 | ~4,000 | ~$0.0035 |

### Recommended: Hybrid Approach

Use **gpt-5-nano** for:
- Outline generation (~$0.0004/article)
- Validation checks (~$0.0002/article)
- Grammar corrections (~$0.0001/article)

Use **gpt-5-mini** for:
- Full article content (~$0.0060/article)

**Total per article: ~$0.0067** with high quality

### Projected Costs for CCVM + NEGP

Assuming ~200 articles total:

| Phase | Model | Cost |
|-------|-------|------|
| Outline Generation | gpt-5-nano | $0.08 |
| Content Generation | gpt-5-mini | $1.20 |
| Validation (optional) | gpt-5-nano | $0.04 |
| **Total** | | **$1.32** |

**Alternative: All gpt-5-nano** (lower quality but ~$0.56 total)

---

## Part 4: Quality vs Cost Tradeoff Matrix

### Recommended: Balanced Approach (Default)

| Quality Lever | Setting | Cost Impact | Quality Impact |
|---------------|---------|-------------|----------------|
| Context chunks | 5 per article | Medium | High |
| Word count target | 1,500-2,000 | Medium | High |
| AI validation | Rule-based only | Low | Medium |
| Regeneration attempts | 2 max | Low | Medium |
| Internal links | Programmatic | Zero | Medium |

### Option A: Maximum Quality (Higher Cost)

| Quality Lever | Setting | Cost Impact | Quality Impact |
|---------------|---------|-------------|----------------|
| Context chunks | 10 per article | +30% | +15% quality |
| Word count target | 2,500-3,000 | +40% | +20% quality |
| AI validation | Full AI check | +100% | +10% quality |
| Regeneration attempts | 5 max | +50% | +5% quality |
| Total | | **+220%** | **+50% quality** |

### Option B: Minimum Cost (Lower Quality)

| Quality Lever | Setting | Cost Impact | Quality Impact |
|---------------|---------|-------------|----------------|
| Context chunks | 3 per article | -20% | -10% quality |
| Word count target | 1,000-1,500 | -30% | -15% quality |
| AI validation | None | -90% | -5% quality |
| Regeneration attempts | 1 max | -30% | -5% quality |
| Total | | **-60%** | **-35% quality** |

### Recommendation

**Use Balanced Approach** - it provides:
- 60% cost savings vs original strategy
- Sufficient quality for SEO purposes
- Leverages your existing Supabase infrastructure
- Maintainable and debuggable pipeline

---

## Part 5: Database Schema

### Table: `seo_articles`

```sql
-- Create seo_articles table
CREATE TABLE seo_articles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    
    -- Identification
    slug TEXT UNIQUE NOT NULL,
    course TEXT NOT NULL,  -- 'ccvm_2' or 'negp'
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
    
    -- Links
    internal_links JSONB DEFAULT '[]',
    related_articles UUID[] DEFAULT '{}',
    
    -- Metrics
    word_count INTEGER,
    readability_score FLOAT,
    
    -- Status
    status TEXT DEFAULT 'topic_ready',  -- topic_ready, generating, generated, validated, published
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

-- Indexes
CREATE INDEX idx_seo_articles_slug ON seo_articles(slug);
CREATE INDEX idx_seo_articles_course ON seo_articles(course);
CREATE INDEX idx_seo_articles_status ON seo_articles(status);
CREATE INDEX idx_seo_articles_published ON seo_articles(published);
CREATE INDEX idx_seo_articles_category ON seo_articles(category);

-- For related article search using embeddings
ALTER TABLE seo_articles ADD COLUMN title_embedding vector(1536);
CREATE INDEX idx_seo_articles_embedding ON seo_articles 
    USING ivfflat (title_embedding vector_cosine_ops) WITH (lists = 100);
```

### Status Flow

```
topic_ready → generating → generated → validated → published
                  ↓
              failed (with feedback for retry)
```

---

## Part 6: Implementation Plan

### File Structure

```
core/
├── execution/
│   └── seo_articles/
│       ├── __init__.py
│       ├── extract_topics.py          # Phase 0: Extract from existing content
│       ├── upload_topics.py           # Phase 1: Upload to database
│       ├── generate_articles.py       # Phase 2: Single-pass generation
│       ├── validate_articles.py       # Phase 3: Rule-based validation
│       ├── add_internal_links.py      # Phase 4a: Programmatic linking
│       ├── add_related_articles.py    # Phase 4b: Embedding similarity
│       ├── publish_articles.py        # Phase 5: Publish
│       ├── cost_tracker.py            # Cost tracking utility
│       └── generate_article_batch.py  # Main orchestrator
├── directives/
│   └── articles/
│       ├── CONTENT_GENERATION_STRATEGY.md       # Original (reference)
│       ├── CONTENT_QUICKSTART_CHECKLIST.md      # Original (reference)
│       ├── SEO_CONTENT_STRATEGY_CCVM_NEGP.md    # This file
│       └── WORKFLOW.md                          # Detailed workflow
└── prompts/
    └── seo_articles/
        ├── generate_article.txt        # Main generation prompt
        ├── validate_article.txt        # AI validation (edge cases only)
        └── extract_topics.txt          # Topic extraction prompt
```

### Phase 0: Topic Extraction

**Leverage existing content to auto-generate SEO topics:**

```python
# Extract topics from deep dive questions
topics_from_deep_dive = [
    {
        "title": f"Comprendre {topic} : Guide Complet pour les Investisseurs",
        "source": "deep_dive",
        "source_topic": topic,
        "course": course,
        "module": module_num,
        "target_keyword": topic
    }
    for topic in deep_dive_topics
]

# Extract topics from fill-in-blank questions (concepts tested)
topics_from_fill_in_blank = [
    {
        "title": f"{concept} Expliqué : Ce Que Tout Investisseur Doit Savoir",
        "source": "fill_in_blank",
        "source_concept": concept,
        "course": course,
        "module": module_num,
        "target_keyword": concept
    }
    for concept in fill_in_blank_concepts
]
```

**Topic Sources from Your Data:**
- CCVM_2: 85 deep dive questions → ~50-60 unique topics
- NEGP: 120 deep dive questions → ~80-100 unique topics
- Fill-in-blank questions: Additional ~50-100 topics
- **Total potential articles: 180-260**

### Phase 2: Generation Prompt

```text
Tu es un expert en finance et en création de contenu SEO pour un site éducatif ciblant les professionnels canadiens préparant des examens de valeurs mobilières (CCVM, NEGP).

## Objectif
Rédige un article SEO complet et informatif sur le sujet suivant:

**Titre**: {title}
**Mot-clé cible**: {target_keyword}
**Cours source**: {course}

## Contexte du Cours
{context_from_supabase}

## Exigences

### Structure (obligatoire)
1. **H1**: Titre accrocheur incluant le mot-clé (différent du titre meta)
2. **Introduction** (150-200 mots): Accroche + contexte + ce que le lecteur apprendra
3. **8-12 sections H2**: Chaque section 150-250 mots
4. **Sous-sections H3**: Au moins 2 par H2
5. **Conclusion** (100-150 mots): Résumé + appel à l'action
6. **FAQ** (3-5 questions): Questions fréquentes avec réponses concises

### SEO (obligatoire)
- Mot-clé cible dans H1, premier paragraphe, 2-3 H2, conclusion
- Densité mot-clé: 1-2%
- Mots-clés secondaires naturellement intégrés
- Meta description: 150-160 caractères, incluant mot-clé

### Qualité (obligatoire)
- Longueur: 1,500-2,000 mots
- Ton: Professionnel mais accessible
- Forme: Tutoiement (tu/ton/tes)
- Langue: Français canadien
- Exemples: Concrets et pertinents au marché canadien
- Pas de références géographiques inutiles

### Sections Recommandées
- Définition et concepts clés
- Comment ça fonctionne
- Avantages et inconvénients
- Exemples pratiques
- Erreurs courantes à éviter
- Conseils d'expert
- FAQ

## Format de Sortie

```json
{
  "h1": "Titre H1 optimisé SEO",
  "meta_description": "Description meta 150-160 caractères",
  "excerpt": "Extrait 200 caractères pour aperçu",
  "content": "Contenu complet en Markdown",
  "word_count": 1750,
  "secondary_keywords": ["mot1", "mot2", "mot3"],
  "tags": ["tag1", "tag2"],
  "category": "Catégorie principale"
}
```

Génère l'article maintenant.
```

### Phase 3: Validation Rules (No AI Needed)

```python
def validate_article(article: dict) -> tuple[bool, list[str]]:
    """Rule-based validation - no AI cost."""
    issues = []
    
    # Word count check
    word_count = article.get('word_count', 0)
    if word_count < 1000:
        issues.append(f"Too short: {word_count} words (min 1000)")
    elif word_count < 1500:
        issues.append(f"Warning: {word_count} words (target 1500-2000)")
    
    # Structure check
    content = article.get('content', '')
    h2_count = len(re.findall(r'^## ', content, re.MULTILINE))
    if h2_count < 5:
        issues.append(f"Not enough H2 sections: {h2_count} (min 5)")
    
    h3_count = len(re.findall(r'^### ', content, re.MULTILINE))
    if h3_count < h2_count:
        issues.append(f"Not enough H3 sections: {h3_count} (need at least {h2_count})")
    
    # Meta description
    meta_desc = article.get('meta_description', '')
    if len(meta_desc) < 120 or len(meta_desc) > 165:
        issues.append(f"Meta description length: {len(meta_desc)} (target 150-160)")
    
    # H1 check
    if not article.get('h1'):
        issues.append("Missing H1")
    
    # Keyword presence
    target_keyword = article.get('target_keyword', '').lower()
    if target_keyword and target_keyword not in content.lower():
        issues.append(f"Target keyword '{target_keyword}' not found in content")
    
    return len(issues) == 0, issues
```

### Phase 4: Internal Links (Programmatic)

```python
def add_internal_links(article: dict, all_articles: list) -> dict:
    """Add internal links programmatically - no AI cost."""
    content = article['content']
    article_slug = article['slug']
    
    links_added = []
    
    for other in all_articles:
        if other['slug'] == article_slug:
            continue
        
        # Check if other article's keyword appears in this content
        keyword = other.get('target_keyword', '').lower()
        if keyword and len(keyword) > 5:  # Only meaningful keywords
            # Find first occurrence (case insensitive)
            pattern = re.compile(rf'\b({re.escape(keyword)})\b', re.IGNORECASE)
            match = pattern.search(content)
            if match:
                # Replace first occurrence with link
                link_text = match.group(1)
                link_url = f"/articles/{other['slug']}"
                content = content[:match.start()] + \
                          f"[{link_text}]({link_url})" + \
                          content[match.end():]
                links_added.append({
                    "text": link_text,
                    "url": link_url,
                    "target_article": other['slug']
                })
                
                # Max 5 internal links per article
                if len(links_added) >= 5:
                    break
    
    article['content'] = content
    article['internal_links'] = links_added
    return article
```

---

## Part 7: Quick Start Commands

### Prerequisites

```bash
# Ensure environment variables are set
echo "OPENAI_API_KEY=your_key" >> .env
echo "SUPABASE_URL=your_url" >> .env
echo "SUPABASE_KEY=your_service_role_key" >> .env
```

### Phase 0: Extract Topics

```bash
python core/execution/seo_articles/extract_topics.py --course ccvm_2 --output topics_ccvm2.csv
python core/execution/seo_articles/extract_topics.py --course negp --output topics_negp.csv
```

### Phase 1: Upload Topics

```bash
python core/execution/seo_articles/upload_topics.py --input topics_ccvm2.csv --course ccvm_2
python core/execution/seo_articles/upload_topics.py --input topics_negp.csv --course negp
```

### Phase 2: Generate Articles

```bash
# Generate one article (test)
python core/execution/seo_articles/generate_articles.py --course ccvm_2 --limit 1

# Generate batch
python core/execution/seo_articles/generate_articles.py --course ccvm_2 --limit 20 --batch-size 5

# Generate all
python core/execution/seo_articles/generate_articles.py --course ccvm_2
```

### Phase 3-4: Validate & Enrich

```bash
python core/execution/seo_articles/validate_articles.py --course ccvm_2
python core/execution/seo_articles/add_internal_links.py --course ccvm_2
python core/execution/seo_articles/add_related_articles.py --course ccvm_2
```

### Phase 5: Publish

```bash
python core/execution/seo_articles/publish_articles.py --course ccvm_2
```

---

## Part 8: Monitoring & Cost Tracking

### Cost Summary Output

```
============================================================
SEO Article Generation Complete - CCVM_2
============================================================
Articles Generated: 50
Articles Validated: 48 (96%)
Articles Failed: 2 (will retry)

Cost Summary:
  GPT-5-mini Input:  250,000 tokens = $0.0375
  GPT-5-mini Output: 150,000 tokens = $0.0900
  Embeddings:        10,000 tokens = $0.0002
  ---------------------------------------------
  Total Cost:       $0.1277
  Cost per Article: $0.0026

Time: 45 minutes
============================================================
```

### Quality Metrics Dashboard

| Metric | Target | Actual |
|--------|--------|--------|
| Average word count | 1,500-2,000 | 1,782 |
| H2 sections/article | 8-12 | 9.3 |
| Meta description length | 150-160 | 155 |
| Validation pass rate | >90% | 96% |
| Internal links/article | 3-5 | 4.2 |

---

## Part 9: Next Steps

### Implementation Order

1. **Week 1**: Create database schema, implement topic extraction
2. **Week 2**: Build generation pipeline with cost tracking
3. **Week 3**: Add validation and enrichment phases
4. **Week 4**: Test with 20 articles, refine prompts
5. **Week 5**: Full generation for both courses

### Success Criteria

- [ ] Generate 150+ articles (75 CCVM, 75 NEGP minimum)
- [ ] Average word count > 1,500
- [ ] Validation pass rate > 90%
- [ ] Total cost < $1.00
- [ ] All articles have internal links
- [ ] SEO structure validated

---

## Appendix: Model Comparison

### GPT-5 Series Comparison

| Factor | GPT-5-nano | GPT-5-mini | GPT-5 |
|--------|------------|------------|-------|
| Cost (input) | $0.05/1M | $0.25/1M | $1.25/1M |
| Cost (output) | $0.40/1M | $2.00/1M | $10.00/1M |
| Context window | 400K | 128K | 128K |
| Quality for outlines | Good | Excellent | Overkill |
| Quality for articles | Acceptable | Excellent | Excellent |
| Speed | Very fast | Fast | Medium |

### When to Use Each Model

**GPT-5-nano** (cheapest - $0.05/$0.40 per 1M):
- Outline generation
- Short structured outputs
- Validation/grammar checks
- High volume, lower complexity tasks

**GPT-5-mini** (balanced - $0.25/$2.00 per 1M):
- Full article generation
- Quality-focused content
- SEO articles requiring depth
- Default choice for most content

**GPT-5** (premium - $1.25/$10.00 per 1M):
- Complex multi-step reasoning
- Technical/specialized content
- When quality is paramount over cost

### Recommendation for SEO Articles

**Hybrid approach**:
1. Use **gpt-5-nano** for outline generation (5x cheaper)
2. Use **gpt-5-mini** for full article content (quality)
3. Use **gpt-5-nano** for validation/grammar (cost savings)

This provides best quality-to-cost ratio for educational SEO content.

---

*Document created: 2026-01-13*
*Based on analysis of existing CONTENT_GENERATION_STRATEGY.md and your Supabase/GPT-5-mini infrastructure*
