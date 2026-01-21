# Vector Store Chunk Retrieval: How It Works

## The Problem

When using the Assistants API with `file_search`, the model retrieves chunks automatically, but **the API does not directly tell you which specific chunks were retrieved** in a simple, accessible way.

## What the Assistants API Provides

### 1. Citations in Response
- The assistant's response includes **citations** that reference source files
- **Limitation**: Citations reference the **entire file**, not specific chunks
- Example: `[citation: file-abc123]` (references the whole file, not chunk 5)

### 2. Run Steps (Advanced)
- The `run.steps` object contains detailed information about tool calls
- You can inspect `run.steps` to see:
  - When `file_search` was called
  - What query was used
  - Which chunks were retrieved (in some cases)
- **Complexity**: Requires parsing the run steps structure

### 3. What's NOT Directly Available
- ❌ Simple list of retrieved chunk IDs
- ❌ The actual text content of retrieved chunks (unless you parse run steps)
- ❌ Chunk boundaries or positions

## Current Implementation

Looking at `core/execution/mcq/multistage_pipeline_assistants.py`, the current code:

1. Creates a thread with a message
2. Creates a run
3. Waits for completion
4. Retrieves the assistant's response (text only)
5. **Does NOT extract information about retrieved chunks**

```python
# Current code only extracts the text response
content_text = content_block.text.value
result = json.loads(content_text)
# No chunk information extracted
```

## Hybrid Approach Options

### Option 1: Extract Chunks from Run Steps (Complex but Accurate)

**How it works:**
1. After the run completes, inspect `run.steps`
2. Find steps where `tool_calls` include `file_search`
3. Extract the retrieved chunk information from tool call outputs
4. Store these chunks locally for regeneration

**Implementation:**
```python
def extract_retrieved_chunks(run, thread_id):
    """Extract chunks retrieved by file_search from run steps."""
    steps = client.beta.threads.runs.steps.list(
        thread_id=thread_id,
        run_id=run.id
    )
    
    retrieved_chunks = []
    for step in steps.data:
        if step.type == 'tool_calls':
            for tool_call in step.tool_calls:
                if tool_call.type == 'file_search':
                    # Extract chunk information
                    # This varies based on API version
                    retrieved_chunks.append({
                        'file_id': tool_call.file_search.file_ids[0],
                        'chunk_text': tool_call.file_search.results[0].content,  # If available
                        # May need to parse differently
                    })
    return retrieved_chunks
```

**Pros:**
- ✅ Uses the exact chunks that were retrieved
- ✅ Maintains semantic relevance
- ✅ Accurate for regeneration

**Cons:**
- ❌ Complex to implement
- ❌ API structure may change
- ❌ May not always have chunk text in response
- ❌ Requires additional API calls to inspect steps

### Option 2: Local Chunking for Regeneration (Simpler)

**How it works:**
1. Use vector store for initial generation (semantic retrieval)
2. For regeneration, use local chunking with the same prompt/question
3. Select chunks locally based on keywords or semantic similarity
4. Send selected chunks directly in prompt (no file_search)

**Implementation:**
```python
# Initial generation: Use vector store
result = assistant_api_with_file_search(prompt, file_id)

# If regeneration needed:
# 1. Extract text from PDF locally (or use cached)
# 2. Chunk text
# 3. Select relevant chunks based on question keywords
# 4. Send chunks directly in prompt
chunks = select_relevant_chunks(question_text, local_chunks)
regenerated = chat_completions_api(prompt + chunks)
```

**Pros:**
- ✅ Simple to implement
- ✅ No need to parse run steps
- ✅ Works with any API (Chat Completions, Claude, etc.)
- ✅ Can use GPT-5-mini for regeneration (cheaper)

**Cons:**
- ❌ May not use the exact same chunks as initial generation
- ❌ Local chunk selection may be less accurate than semantic search
- ❌ Requires local PDF extraction/chunking

### Option 3: Store Question + Context Together (Recommended)

**How it works:**
1. Use vector store for initial generation
2. Store the generated question along with the prompt used
3. For regeneration, reuse the same prompt (which will trigger similar file_search)
4. OR: Store the question + manually extract relevant context from PDF

**Implementation:**
```python
# Initial generation
question_data = {
    'question': generated_question,
    'prompt_used': prompt_text,
    'file_id': file_id,
    'module': module_num
}

# For regeneration:
# Option A: Reuse same prompt (will retrieve similar chunks)
regenerated = assistant_api_with_file_search(
    question_data['prompt_used'], 
    question_data['file_id']
)

# Option B: Extract context locally based on question keywords
relevant_chunks = extract_context_for_question(
    question_data['question'],
    pdf_path
)
regenerated = chat_completions_api(
    regeneration_prompt + relevant_chunks
)
```

**Pros:**
- ✅ Simple and flexible
- ✅ Can choose best approach per question
- ✅ No complex parsing needed
- ✅ Works with any API

**Cons:**
- ⚠️ May not get exact same chunks (but usually close enough)

## Recommended Hybrid Approach

**For Short Answer Generation:**

### Strategy: Smart Context Caching

1. **Initial Generation (Vector Store):**
   - Use Assistants API with file_search
   - Store: question, prompt, file_id, module

2. **Regeneration (Local Chunking):**
   - Extract PDF text locally (cached)
   - Chunk text (cached)
   - Select chunks based on question keywords + module context
   - Use Chat Completions API (GPT-5-mini) with chunks in prompt
   - Much cheaper than file_search ($0.0025 per query)

3. **Why This Works:**
   - Initial generation gets best quality (semantic search)
   - Regeneration is cheaper (no file_search fee)
   - Local chunking is fast and predictable
   - Question keywords usually indicate which chunks are relevant

### Example Implementation:

```python
def generate_short_answer_hybrid(module_num, question_count):
    """Generate short answers using hybrid approach."""
    
    # Step 1: Initial generation with vector store
    questions = generate_with_vector_store(module_num, question_count)
    
    # Step 2: Validate questions
    approved, rejected = validate_questions(questions)
    
    # Step 3: Regenerate rejected questions with local chunks
    if rejected:
        # Extract and chunk PDF locally (cached)
        pdf_path = f"courses/ccvm_2/source/chapters/Module_{module_num}.pdf"
        chunks = get_cached_chunks(pdf_path)  # Or extract if not cached
        
        regenerated = []
        for rejected_q in rejected:
            # Select relevant chunks based on question
            relevant_chunks = select_chunks_by_keywords(
                rejected_q['question'],
                chunks
            )
            
            # Regenerate with Chat Completions (cheaper)
            new_q = regenerate_with_chunks(
                rejected_q,
                relevant_chunks,
                model="gpt-5-mini"  # Much cheaper
            )
            regenerated.append(new_q)
        
        # Re-validate regenerated questions
        approved.extend(validate_questions(regenerated)[0])
    
    return approved
```

## Cost Comparison: Hybrid vs Pure Vector Store

### Pure Vector Store (All Generations):
- Initial: $0.0037 per question
- Regeneration: $0.0037 per question (same cost)
- **150 questions (20% rejection rate):**
  - Initial: 150 × $0.0037 = $0.56
  - Regeneration: 30 × $0.0037 = $0.11
  - **Total: $0.67**

### Hybrid Approach:
- Initial (vector store): $0.0037 per question
- Regeneration (local chunks): $0.0019 per question (no file_search fee)
- **150 questions (20% rejection rate):**
  - Initial: 150 × $0.0037 = $0.56
  - Regeneration: 30 × $0.0019 = $0.06
  - **Total: $0.62**
  - **Savings: $0.05 (7.5%)**

**For larger batches with higher rejection rates, savings increase.**

## Answer to Your Question

**Q: Does vector store output specify which chunks were used?**

**A: Not directly.** The API provides:
- Citations referencing the file (not specific chunks)
- Run steps that can be parsed (complex)
- No simple "chunk list" in the response

**Q: Are chunks for regeneration determined locally?**

**A: In the hybrid approach, yes.** For regeneration:
- We use local chunking (extract PDF → chunk → select relevant chunks)
- We don't try to extract chunks from the initial vector store call
- This is simpler and still effective

## Recommendation

**Use Option 3 (Smart Context Caching):**
- Initial generation: Vector store (best quality)
- Regeneration: Local chunking (cheaper, simpler)
- Store questions with metadata for context
- Select chunks locally based on question keywords

This gives you the best of both worlds: quality from semantic search for initial generation, and cost savings from local chunking for regeneration.
