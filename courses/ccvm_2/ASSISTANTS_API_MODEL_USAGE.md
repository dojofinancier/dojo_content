# Assistants API Model Usage: GPT-5.2 and GPT-5-mini

## Key Finding: GPT-5.2 IS Supported ✅

**Good news:** GPT-5.2 **IS supported** in the Assistants API and works with the `file_search` tool. You can use it for your short answer generation workflow.

## How Models Work in Assistants API

### Important Limitation: One Model Per Assistant

**In the Assistants API, you CANNOT use different models for file_search vs generation in a single assistant call.**

Here's how it actually works:

1. **Assistant Model (e.g., GPT-5.2):**
   - Set when creating the assistant: `assistant = client.beta.assistants.create(model="gpt-5.2", ...)`
   - This model is used for:
     - **Deciding when to use file_search** (tool selection)
     - **Processing retrieved chunks** (understanding context)
     - **Generating the response** (creating questions/answers)

2. **File Search Embeddings:**
   - Uses `text-embedding-3-large` model (separate, automatic)
   - This is **NOT configurable** - it's always the same embedding model
   - Only used for creating embeddings and finding relevant chunks
   - **Does NOT affect generation quality or cost**

**Key Point:** The assistant model (GPT-5.2) handles both the file_search tool usage AND the generation. You cannot split these.

## Workflow API Calls for Short Answer Generation

### Simple Workflow (Single Stage):

For short answer generation, you typically have:

1. **One Assistants API Call per Question (or batch):**
   - Create thread with prompt
   - Create run with assistant (GPT-5.2)
   - Assistant uses file_search internally (automatic)
   - Assistant generates response
   - **Total: 1 API call per question/batch**

### Multi-Stage Workflow (Like MCQ):

If you want a multi-stage approach similar to MCQ:

1. **Stage 1: Generate Core Questions**
   - 1 Assistants API call (GPT-5.2)
   - Uses file_search to retrieve context
   - Generates questions

2. **Stage 2: Enhance/Validate** (optional)
   - Additional API calls if needed
   - Could use different model here

**For short answers, you likely only need 1 stage (simpler than MCQ).**

## Solution: Hybrid Approach with Different Models

Since you can't use different models in a single assistant, here's how to achieve what you want:

### Strategy: Two-Phase Approach

**Phase 1: Initial Generation (Assistants API with GPT-5.2)**
- Use GPT-5.2 assistant with file_search
- Get best quality through semantic retrieval
- Generate initial questions

**Phase 2: Regeneration (Chat Completions API with GPT-5-mini)**
- For rejected questions, use Chat Completions API
- Use GPT-5-mini (much cheaper)
- Use local chunks (no file_search fee)
- Regenerate with feedback

### Implementation:

```python
def generate_short_answer_hybrid(module_num, question_count):
    """Generate short answers using GPT-5.2 for initial, GPT-5-mini for regeneration."""
    
    # Phase 1: Initial generation with GPT-5.2 + file_search
    questions = generate_with_assistants_api(
        module_num=module_num,
        question_count=question_count,
        model="gpt-5.2",  # Used for file_search + generation
        use_file_search=True
    )
    
    # Phase 2: Validate
    approved, rejected = validate_questions(questions)
    
    # Phase 3: Regenerate rejected with GPT-5-mini + local chunks
    if rejected:
        # Extract PDF locally (cached)
        pdf_path = f"courses/ccvm_2/source/chapters/Module_{module_num}.pdf"
        chunks = get_cached_chunks(pdf_path)
        
        regenerated = []
        for rejected_q in rejected:
            # Select relevant chunks
            relevant_chunks = select_chunks_by_keywords(
                rejected_q['question'],
                chunks
            )
            
            # Use Chat Completions API with GPT-5-mini (cheaper)
            new_q = regenerate_with_chat_completions(
                rejected_q,
                relevant_chunks,
                model="gpt-5-mini"  # Much cheaper than GPT-5.2
            )
            regenerated.append(new_q)
        
        approved.extend(validate_questions(regenerated)[0])
    
    return approved
```

## Cost Comparison

### Option 1: Pure GPT-5.2 (Assistants API)
- Initial: GPT-5.2 pricing per question
- Regeneration: GPT-5.2 pricing per question (same cost)
- **Most expensive, but best quality**

### Option 2: Hybrid (GPT-5.2 initial + GPT-5-mini regeneration)
- Initial: GPT-5.2 pricing per question
- Regeneration: GPT-5-mini pricing per question (much cheaper)
- **Best balance: quality + cost savings**

### Option 3: Pure GPT-5-mini (Chat Completions + local chunks)
- Initial: GPT-5-mini pricing per question
- Regeneration: GPT-5-mini pricing per question
- **Cheapest, but no semantic retrieval**

## GPT-5.2 Pricing (Need to Verify)

You'll need to check current GPT-5.2 pricing, but typically:
- More expensive than GPT-5-mini
- Better quality than GPT-5-mini
- Supports Assistants API with file_search

## Recommended Workflow for Short Answer

### Single-Stage with Hybrid Regeneration:

```
1. Generate Questions (GPT-5.2 + file_search)
   ├── Assistants API call
   ├── GPT-5.2 model
   ├── file_search tool (automatic)
   └── Generate questions

2. Validate Questions
   ├── Rule-based validation
   └── AI validation (optional, GPT-5-mini)

3. Regenerate Rejected (GPT-5-mini + local chunks)
   ├── Chat Completions API call
   ├── GPT-5-mini model
   ├── Local chunks (no file_search)
   └── Regenerate with feedback
```

**API Calls:**
- Initial: 1 Assistants API call per batch (GPT-5.2)
- Regeneration: 1 Chat Completions API call per rejected question (GPT-5-mini)

## Answer to Your Questions

**Q: Can I use GPT-5.2 for file_search and GPT-5-mini for generation?**

**A: Not in a single assistant call.** However:
- ✅ Use GPT-5.2 assistant (handles file_search + generation)
- ✅ Use GPT-5-mini for regeneration (Chat Completions API with local chunks)
- ✅ This gives you best quality initially, cost savings on regeneration

**Q: How many API calls in the workflow?**

**A: For short answer generation:**
- **Initial generation:** 1 Assistants API call per batch (GPT-5.2)
- **Regeneration:** 1 Chat Completions API call per rejected question (GPT-5-mini)
- **Validation:** Optional AI validation calls (GPT-5-mini)

**Example for 10 questions:**
- Initial: 1 call (generates 10 questions)
- If 2 rejected: 2 calls (regenerate 2 questions)
- **Total: 3 API calls**

## Implementation Notes

### Using GPT-5.2 in Assistants API:

```python
# Create assistant with GPT-5.2
assistant = client.beta.assistants.create(
    name="Short Answer Generator",
    instructions="Generate short answer questions...",
    model="gpt-5.2",  # ✅ Supported
    tools=[{"type": "file_search"}],
    tool_resources={
        "file_search": {
            "vector_store_ids": [vector_store_id]
        }
    }
)

# Use assistant (file_search happens automatically)
run = client.beta.threads.runs.create(
    thread_id=thread.id,
    assistant_id=assistant.id
)
```

### Using GPT-5-mini for Regeneration:

```python
# Chat Completions API (no file_search)
response = client.chat.completions.create(
    model="gpt-5-mini",  # ✅ Much cheaper
    messages=[
        {"role": "system", "content": "Regenerate question..."},
        {"role": "user", "content": prompt + local_chunks}
    ]
)
```

## Recommendation

**Use the Hybrid Approach:**
1. **Initial Generation:** GPT-5.2 + file_search (Assistants API)
   - Best quality through semantic retrieval
   - One-time cost per batch

2. **Regeneration:** GPT-5-mini + local chunks (Chat Completions API)
   - Much cheaper for retries
   - No file_search fee
   - Still good quality

This gives you:
- ✅ GPT-5.2 quality for initial generation
- ✅ GPT-5-mini cost savings for regeneration
- ✅ Semantic retrieval benefits
- ✅ Flexibility to use different models per phase
