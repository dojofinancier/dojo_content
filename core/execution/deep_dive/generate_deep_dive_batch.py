#!/usr/bin/env python3
"""
Generate deep dive questions using Supabase semantic search and GPT-5-mini.
Single-stage generation: instructions + topic + 3 questions in one API call.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

# Import lock file utility
try:
    from core.execution.common.lock_file import LockFile
except ImportError:
    # Fallback if lock_file not available
    LockFile = None

try:
    from supabase import create_client, Client
except ImportError:
    print("Error: supabase-py not installed. Install with: pip install supabase", file=sys.stderr)
    sys.exit(1)

try:
    from openai import OpenAI
except ImportError:
    print("Error: openai not installed. Install with: pip install openai", file=sys.stderr)
    sys.exit(1)

# Try to load dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def query_supabase_chunks(
    supabase: Client,
    course: str,
    module_num: int,
    query_text: str,
    top_k: int = 5
) -> List[Dict]:
    """
    Query Supabase for relevant chunks using semantic search.
    
    Args:
        supabase: Supabase client
        course: Course name (e.g., 'ccvm_2')
        module_num: Module number to search in
        query_text: Query text for semantic search
        top_k: Number of chunks to retrieve
    
    Returns:
        List of chunk dictionaries with text and metadata
    """
    # Generate embedding for query
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        raise ValueError("OPENAI_API_KEY not set")
    
    openai_client = OpenAI(api_key=openai_key)
    response = openai_client.embeddings.create(
        model="text-embedding-3-small",  # Matches indexed embeddings (1536 dims)
        input=query_text
    )
    query_embedding = response.data[0].embedding
    
    # Query Supabase using pgvector
    all_chunks = supabase.table("chunks").select("*").eq("course", course).eq("module_num", module_num).execute()
    
    if not all_chunks.data:
        return []
    
    # Calculate cosine similarity manually
    import numpy as np
    query_vec = np.array(query_embedding, dtype=np.float32)
    chunks_with_similarity = []
    
    for chunk in all_chunks.data:
        if chunk.get("embedding"):
            # Ensure embedding is a list of floats
            embedding = chunk["embedding"]
            if isinstance(embedding, str):
                try:
                    import json
                    embedding = json.loads(embedding)
                except:
                    embedding = embedding.strip('[]').split(',')
                    embedding = [float(x.strip()) for x in embedding]
            
            # Convert to numpy array
            chunk_vec = np.array(embedding, dtype=np.float32)
            
            # Calculate cosine similarity
            dot_product = np.dot(query_vec, chunk_vec)
            norm_query = np.linalg.norm(query_vec)
            norm_chunk = np.linalg.norm(chunk_vec)
            if norm_query > 0 and norm_chunk > 0:
                similarity = dot_product / (norm_query * norm_chunk)
                chunks_with_similarity.append((similarity, chunk))
    
    # Sort by similarity and take top_k
    chunks_with_similarity.sort(reverse=True, key=lambda x: x[0])
    return [chunk for _, chunk in chunks_with_similarity[:top_k]]


def generate_deep_dives_batch(
    course: str,
    module_num: int,
    count: int,
    supabase: Client,
    openai_client: OpenAI,
    prompt_template: str,
    batch_size: int = 3,
    previous_questions: str = "",
    cost_tracker = None
) -> tuple[List[Dict], Dict]:
    """
    Generate deep dive questions in batches.
    
    Args:
        course: Course name
        module_num: Module number
        count: Total number of deep dives to generate
        supabase: Supabase client
        openai_client: OpenAI client
        prompt_template: Prompt template for generation
        batch_size: Deep dives per batch
        previous_questions: Previous questions feedback text
        cost_tracker: Cost tracker instance
    
    Returns:
        Tuple of (list of generated deep dives, usage summary)
    """
    all_deep_dives = []
    batches = (count + batch_size - 1) // batch_size
    max_total_batches = batches * 3  # Allow up to 3x batches to account for filtering
    
    batch_num = 0
    while len(all_deep_dives) < count and batch_num < max_total_batches:
        batch_count = min(batch_size, count - len(all_deep_dives))
        if batch_count <= 0:
            break
        
        print(f"  Generating batch {batch_num + 1} ({batch_count} deep dives needed, {len(all_deep_dives)}/{count} total)...")
        
        # Query Supabase for relevant chunks (use module context)
        query_text = f"Module {module_num} content for generating deep dive questions"
        chunks = query_supabase_chunks(supabase, course, module_num, query_text, top_k=5)
        
        if not chunks:
            print(f"    WARNING: No chunks found for Module {module_num}", file=sys.stderr)
            continue
        
        # Combine chunks into context
        context = "\n\n".join([
            f"[Chunk {i+1}]\n{chunk.get('chunk_text', '')}"
            for i, chunk in enumerate(chunks)
        ])
        
        # Build list of previously generated deep dives in THIS run to avoid duplicates
        current_run_previous = ""
        if all_deep_dives:
            # Format previously generated deep dives from current run
            prev_deep_dives_list = []
            for dd in all_deep_dives:
                prev_deep_dives_list.append(f"- Topic: {dd.get('Topic', '')} | Instructions: {dd.get('Instructions', '')}")
            current_run_previous = "\n".join(prev_deep_dives_list)
        
        # Combine previous_questions (from previous attempts) with current run deep dives
        combined_previous = ""
        if previous_questions:
            combined_previous += "Questions approfondies des tentatives précédentes:\n" + previous_questions
        if current_run_previous:
            if combined_previous:
                combined_previous += "\n\n"
            combined_previous += f"Questions approfondies déjà générées dans cette tentative ({len(all_deep_dives)} deep dives):\n{current_run_previous}"
        
        # Format prompt
        prompt = prompt_template.format(
            module_num=module_num,
            count=batch_count,
            context=context,
            previous_questions=combined_previous if combined_previous else ""
        )
        
        # Generate with GPT-5-mini
        try:
            response = openai_client.chat.completions.create(
                model="gpt-5-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "Vous êtes un expert dans la création de questions approfondies (deep dive) pour les examens de finance réglementaire canadienne (CCVM). Répondez uniquement en JSON valide avec le format exact demandé."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                response_format={"type": "json_object"}
            )
            
            # Track usage for cost calculation
            usage = response.usage
            if usage:
                response._usage = {
                    "prompt_tokens": usage.prompt_tokens,
                    "completion_tokens": usage.completion_tokens,
                    "total_tokens": usage.total_tokens
                }
            
            result = json.loads(response.choices[0].message.content)
            deep_dives = result.get("deep_dives", [])
            
            # Filter out deep dives that are too similar to already generated ones
            # Check similarity based on Topic field
            filtered_deep_dives = []
            for new_dd in deep_dives:
                new_topic = new_dd.get("Topic", "").lower().strip()
                is_duplicate = False
                
                # Check against all previously generated deep dives
                for existing_dd in all_deep_dives:
                    existing_topic = existing_dd.get("Topic", "").lower().strip()
                    
                    # Remove punctuation and normalize
                    import re
                    new_clean = re.sub(r'[^\w\s]', '', new_topic)
                    existing_clean = re.sub(r'[^\w\s]', '', existing_topic)
                    
                    # Simple similarity: if topics share >50% of words, consider duplicate
                    new_words = set(new_clean.split())
                    existing_words = set(existing_clean.split())
                    
                    if len(new_words) > 0 and len(existing_words) > 0:
                        # Remove common stop words for better comparison
                        stop_words = {"les", "des", "une", "un", "de", "du", "la", "le", "et", "ou", "à", "au", "pour", "dans", "sur", "par", "avec", "que", "qui", "quoi", "avant", "après", "obtenir", "doit", "doivent", "peut", "peuvent", "aux", "est", "sont", "être", "plan", "savings", "retirement", "registered"}
                        new_words = new_words - stop_words
                        existing_words = existing_words - stop_words
                        
                        if len(new_words) > 0 and len(existing_words) > 0:
                            overlap = len(new_words & existing_words)
                            similarity = overlap / max(len(new_words), len(existing_words))
                            
                            # Also check if they share key content words
                            min_length_words = [w for w in new_words if len(w) > 4]
                            existing_min_length = [w for w in existing_words if len(w) > 4]
                            content_overlap = len(set(min_length_words) & set(existing_min_length))
                            
                            if similarity > 0.50 or (content_overlap >= 3 and len(min_length_words) > 0):
                                is_duplicate = True
                                print(f"    Skipping duplicate deep dive (similarity: {similarity:.2f}, content: {content_overlap}): {new_dd.get('Topic', '')[:60]}...")
                                break
                
                if not is_duplicate:
                    filtered_deep_dives.append(new_dd)
            
            # Add metadata to filtered deep dives
            for dd in filtered_deep_dives:
                dd["module_num"] = module_num
                dd["generated_at"] = datetime.now().isoformat()
                dd["batch_num"] = batch_num + 1
            
            all_deep_dives.extend(filtered_deep_dives)
            if len(filtered_deep_dives) < len(deep_dives):
                print(f"    Generated {len(deep_dives)} deep dives, filtered {len(deep_dives) - len(filtered_deep_dives)} duplicates, kept {len(filtered_deep_dives)}")
            else:
                print(f"    Generated {len(deep_dives)} deep dives")
            
            # Track costs
            if cost_tracker and hasattr(response, '_usage'):
                cost_tracker.add_chat_completion(response._usage)
            
        except Exception as e:
            print(f"    ERROR generating batch: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
        
        batch_num += 1
        
        # Rate limiting
        time.sleep(0.5)
    
    # Return deep dives and usage summary
    usage_summary = {
        "total_deep_dives": len(all_deep_dives),
        "batches": batches
    }
    return all_deep_dives, usage_summary


def generate_deep_dive_batch(
    course: str,
    module_num: int,
    count: int,
    supabase_url: str,
    supabase_key: str,
    prompt_template_path: Path,
    output_file: Path,
    batch_size: int = 3,
    previous_questions: str = ""
) -> Dict:
    """
    Generate deep dive questions for a module.
    
    Args:
        course: Course name
        module_num: Module number
        count: Number of deep dives to generate
        supabase_url: Supabase project URL
        supabase_key: Supabase service role key
        prompt_template_path: Path to prompt template
        output_file: Output JSON file path
        batch_size: Deep dives per batch
        previous_questions: Previous questions feedback text
    
    Returns:
        Dictionary with generation results
    """
    # Initialize clients
    supabase: Client = create_client(supabase_url, supabase_key)
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        raise ValueError("OPENAI_API_KEY not set in environment")
    openai_client = OpenAI(api_key=openai_key)
    
    # Load prompt template
    if not prompt_template_path.exists():
        raise FileNotFoundError(f"Prompt template not found: {prompt_template_path}")
    prompt_template = prompt_template_path.read_text(encoding='utf-8')
    
    print(f"Generating {count} deep dive questions for Module {module_num}")
    print(f"Using Supabase semantic search + GPT-5-mini")
    
    # Initialize cost tracker
    import sys
    cost_tracker_path = Path(__file__).parent / "cost_tracker.py"
    import importlib.util
    spec = importlib.util.spec_from_file_location("cost_tracker", cost_tracker_path)
    cost_tracker_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cost_tracker_module)
    CostTracker = cost_tracker_module.CostTracker
    cost_tracker = CostTracker()
    
    # Generate deep dives
    deep_dives, usage_summary = generate_deep_dives_batch(
        course=course,
        module_num=module_num,
        count=count,
        supabase=supabase,
        openai_client=openai_client,
        prompt_template=prompt_template,
        batch_size=batch_size,
        previous_questions=previous_questions,
        cost_tracker=cost_tracker
    )
    
    # Save output
    output_data = {
        "module_num": module_num,
        "generated_count": len(deep_dives),
        "requested_count": count,
        "generated_at": datetime.now().isoformat(),
        "questions": deep_dives,  # Use "questions" for consistency with other workflows
        "cost": cost_tracker.get_breakdown(),
        "usage": {
            "gpt5_mini_input_tokens": cost_tracker.gpt5_mini_input_tokens,
            "gpt5_mini_output_tokens": cost_tracker.gpt5_mini_output_tokens,
            "embedding_tokens": cost_tracker.embedding_tokens
        }
    }
    
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(output_data, indent=2, ensure_ascii=False), encoding='utf-8')
    
    print(f"\n[OK] Generated {len(deep_dives)} deep dives")
    print(f"  Saved to: {output_file}")
    
    return output_data


def main():
    parser = argparse.ArgumentParser(description="Generate deep dive questions using Supabase + GPT-5-mini")
    parser.add_argument("--course", required=True, help="Course name (e.g., ccvm_2)")
    parser.add_argument("--module", type=int, required=True, help="Module number")
    parser.add_argument("--count", type=int, required=True, help="Number of deep dives to generate")
    parser.add_argument("--supabase-url", help="Supabase URL (or set SUPABASE_URL env var)")
    parser.add_argument("--supabase-key", help="Supabase key (or set SUPABASE_KEY env var)")
    parser.add_argument("--prompt-template", default="core/prompts/deep_dive/generate_deep_dive.txt", help="Prompt template path")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--batch-size", type=int, default=3, help="Deep dives per batch")
    parser.add_argument("--previous-questions-file", help="Path to file with previous questions feedback")
    
    args = parser.parse_args()
    
    # Get Supabase credentials
    supabase_url = args.supabase_url or os.getenv("SUPABASE_URL")
    supabase_key = args.supabase_key or os.getenv("SUPABASE_KEY")
    
    if not supabase_url or not supabase_key:
        print("Error: Supabase URL and key required", file=sys.stderr)
        sys.exit(1)
    
    # Resolve paths
    workspace_root = Path(__file__).parent.parent.parent.parent
    prompt_template_path = workspace_root / args.prompt_template
    output_file = Path(args.output)
    
    # Check for existing lock file (prevent concurrent runs)
    if LockFile:
        output_dir = output_file.parent
        lock = LockFile(
            lock_path=output_dir / f'.generate_deep_dive_{args.course}_module_{args.module}.lock',
            script_name='generate_deep_dive_batch.py',
            context={'course': args.course, 'module': args.module}
        )
        
        if not lock.acquire():
            print("\n" + "=" * 70, file=sys.stderr)
            print("ERROR: Script is already running!", file=sys.stderr)
            print("=" * 70, file=sys.stderr)
            print(lock.error_message, file=sys.stderr)
            print("\nExiting to prevent duplicate API calls and costs.", file=sys.stderr)
            sys.exit(1)
        
        print(f"Lock file created: {lock.lock_path}")
    
    # Load previous questions feedback if provided
    previous_questions = ""
    if args.previous_questions_file:
        feedback_file = Path(args.previous_questions_file)
        if feedback_file.exists():
            previous_questions = feedback_file.read_text(encoding='utf-8')
    
    try:
        generate_deep_dive_batch(
            course=args.course,
            module_num=args.module,
            count=args.count,
            supabase_url=supabase_url,
            supabase_key=supabase_key,
            prompt_template_path=prompt_template_path,
            output_file=output_file,
            batch_size=args.batch_size,
            previous_questions=previous_questions
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
