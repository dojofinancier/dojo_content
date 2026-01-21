# Short Answer Question Generation - Setup Guide

## Prerequisites

1. **Supabase Account** (Free tier is sufficient)
   - Sign up at https://supabase.com
   - Create a new project
   - Note your project URL and service role key

2. **OpenAI API Key**
   - Get your API key from https://platform.openai.com
   - Ensure you have access to `gpt-5-mini` and `text-embedding-3-small`

3. **Environment Variables**
   - Set `SUPABASE_URL` to your Supabase project URL
   - Set `SUPABASE_KEY` to your Supabase service role key
   - Set `OPENAI_API_KEY` to your OpenAI API key

## Setup Steps

### 1. Create Supabase Database Schema

**Option A: Using MCP Tools (Recommended)**
The database schema has already been set up using Supabase MCP tools. The `chunks` table and `match_chunks` function are ready to use.

**Option B: Manual Setup**
If you need to recreate the schema, run the SQL in `courses/ccvm_2/supabase_setup.sql` in your Supabase SQL Editor:

```bash
# Copy the SQL from supabase_setup.sql and paste into Supabase SQL Editor
# Or use Supabase CLI if you have it configured
```

**Note:** We're using `text-embedding-3-small` (1536 dimensions) which can be indexed for fast queries. The vector index has been created for optimal performance.

This setup will:
- Enable the `pgvector` extension
- Create the `chunks` table with vector column (1536 dimensions for text-embedding-3-small)
- Create vector index (IVFFlat) for fast semantic search
- Create the `match_chunks` RPC function for semantic search

### 2. Index PDF Modules

Index your PDF modules to Supabase:

```bash
python core/execution/short_answer/setup_supabase_index.py \
    --course ccvm_2 \
    --modules 13 14 15  # Optional: specific modules, or omit for all
```

This will:
- Extract text from PDFs
- Chunk the text (6000 chars with 200 overlap)
- Generate embeddings using OpenAI `text-embedding-3-small` (1536 dims, indexed)
- Store in Supabase with metadata

**Note:** This is a one-time setup. The script will skip already-indexed chunks.

### 3. Generate Questions

Generate short answer questions for a module:

```bash
python core/cli.py generate-short-answer \
    --module 13 \
    --count 10 \
    --course ccvm_2
```

Or use the script directly:

```bash
python core/execution/short_answer/generate_module_questions.py \
    --module 13 \
    --required 10 \
    --course ccvm_2
```

## Workflow Overview

1. **Generation**: Query Supabase for relevant chunks → Generate questions with GPT-5-mini
2. **Rule-Based Validation**: Fast format/structure checks
3. **AI-Based Validation**: Content quality checks with GPT-5-mini
4. **Regeneration**: Retry rejected questions with feedback (uses Supabase semantic search)
5. **Export**: Convert approved questions to CSV format

## Output Structure

```
courses/ccvm_2/
├── output/
│   └── short_answer/
│       ├── csv/
│       │   └── short_answer_module_13_batch_1.csv
│       └── needs_review/
│           └── md/
└── tmp/
    └── short_answer_generation/
        └── module_13/
            ├── attempt_1_generated/
            ├── attempt_1_rule_validated/
            ├── attempt_1_ai_validated/
            └── regenerated/
```

## Troubleshooting

### Supabase Connection Issues
- Verify `SUPABASE_URL` and `SUPABASE_KEY` are set correctly
- Check that the `chunks` table and `match_chunks` function exist
- Ensure pgvector extension is enabled

### No Chunks Found
- Run the indexing script first: `setup_supabase_index.py`
- Check that modules are indexed: Query `SELECT COUNT(*) FROM chunks WHERE module_num = 13;`

### API Errors
- Verify `OPENAI_API_KEY` is set
- Check API rate limits and quotas
- Ensure you have access to `gpt-5-mini` and `text-embedding-3-small`

### Generation Issues
- Check prompt template exists: `core/prompts/short_answer/generate_short_answer.txt`
- Verify Supabase RPC function `match_chunks` is created
- Review error logs in `tmp/short_answer_generation/`

## Cost Estimates

- **Setup (one-time)**: ~$0.20 (embeddings for 15 modules)
- **Per 150 questions**: ~$0.02 (GPT-5-mini generation)
- **Supabase queries**: $0 (FREE on free tier)
- **Monthly**: $0 (Supabase free tier - 500MB sufficient for ~180 modules)

## Next Steps

1. Test with one module (e.g., Module 13)
2. Review generated questions in CSV output
3. Adjust prompts/configs based on results
4. Scale to all modules
