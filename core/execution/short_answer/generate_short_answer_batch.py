#!/usr/bin/env python3
"""
Generate short answer questions using Supabase semantic search and GPT-5-mini.
Single-stage generation: question + up to 3 correct answers in one API call.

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
        model="text-embedding-3-small",  # Changed to match indexed embeddings (1536 dims)
        input=query_text
    )
    query_embedding = response.data[0].embedding
    
    # Query Supabase using pgvector
    # Note: supabase-py RPC doesn't handle vector types well, so we use direct query + manual similarity
    # This is still fast for small datasets (<500 chunks per module) and works reliably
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
                # If it's a string, try to parse it (Supabase may return as string)
                try:
                    import json
                    # Try parsing as JSON array
                    embedding = json.loads(embedding)
                except:
                    # If that fails, try parsing the string representation
                    # Format: "[0.1, 0.2, ...]" or just remove brackets and split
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


def generate_questions_batch(
    course: str,
    module_num: int,
    count: int,
    supabase: Client,
    openai_client: OpenAI,
    prompt_template: str,
    batch_size: int = 5,
    previous_questions: str = "",
    cost_tracker = None
) -> tuple[List[Dict], Dict]:
    """
    Generate short answer questions in batches.
    
    Args:
        module_num: Module number
        count: Total number of questions to generate
        supabase: Supabase client
        openai_client: OpenAI client
        prompt_template: Prompt template for generation
        batch_size: Questions per batch
    
    Returns:
        List of generated questions
    """
    all_questions = []
    batches = (count + batch_size - 1) // batch_size
    max_total_batches = batches * 3  # Allow up to 3x batches to account for filtering
    
    batch_num = 0
    while len(all_questions) < count and batch_num < max_total_batches:
        batch_count = min(batch_size, count - len(all_questions))
        if batch_count <= 0:
            break
        
        print(f"  Generating batch {batch_num + 1} ({batch_count} questions needed, {len(all_questions)}/{count} total)...")
        
        # Query Supabase for relevant chunks (use module context)
        query_text = f"Module {module_num} content for generating short answer questions"
        chunks = query_supabase_chunks(supabase, course, module_num, query_text, top_k=5)
        
        if not chunks:
            print(f"    WARNING: No chunks found for Module {module_num}", file=sys.stderr)
            continue
        
        # Combine chunks into context
        context = "\n\n".join([
            f"[Chunk {i+1}]\n{chunk.get('chunk_text', '')}"
            for i, chunk in enumerate(chunks)
        ])
        
        # Build list of previously generated questions in THIS run to avoid duplicates
        current_run_previous = ""
        if all_questions:
            # Format previously generated questions from current run
            prev_questions_list = []
            for q in all_questions:
                prev_questions_list.append(f"- {q.get('Question', '')}")
            current_run_previous = "\n".join(prev_questions_list)
        
        # Combine previous_questions (from previous attempts) with current run questions
        combined_previous = ""
        if previous_questions:
            combined_previous += "Questions des tentatives précédentes:\n" + previous_questions
        if current_run_previous:
            if combined_previous:
                combined_previous += "\n\n"
            combined_previous += f"Questions déjà générées dans cette tentative ({len(all_questions)} questions):\n{current_run_previous}"
        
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
                        "content": "Vous êtes un expert dans la création de questions à réponse courte pour les examens de finance réglementaire canadienne (CCVM). Répondez uniquement en JSON valide avec le format exact demandé."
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
                # Store usage in response for cost tracking
                response._usage = {
                    "prompt_tokens": usage.prompt_tokens,
                    "completion_tokens": usage.completion_tokens,
                    "total_tokens": usage.total_tokens
                }
            
            result = json.loads(response.choices[0].message.content)
            questions = result.get("questions", [])
            
            # Filter out questions that are too similar to already generated ones
            # Simple similarity check: if question text is very similar (after normalization), skip it
            filtered_questions = []
            for new_q in questions:
                new_question_text = new_q.get("Question", "").lower().strip()
                is_duplicate = False
                
                # Check against all previously generated questions
                for existing_q in all_questions:
                    existing_question_text = existing_q.get("Question", "").lower().strip()
                    
                    # Remove punctuation and normalize
                    import re
                    new_clean = re.sub(r'[^\w\s]', '', new_question_text)
                    existing_clean = re.sub(r'[^\w\s]', '', existing_question_text)
                    
                    # Simple similarity: if questions share >60% of words, consider duplicate
                    new_words = set(new_clean.split())
                    existing_words = set(existing_clean.split())
                    
                    if len(new_words) > 0 and len(existing_words) > 0:
                        # Remove common stop words for better comparison
                        stop_words = {"quels", "sont", "les", "des", "une", "un", "de", "du", "la", "le", "et", "ou", "à", "au", "pour", "dans", "sur", "par", "avec", "que", "qui", "quoi", "comment", "nommez", "citez", "donnez", "quelle", "quelles", "avant", "après", "avant", "obtenir", "doit", "doivent", "peut", "peuvent"}
                        new_words = new_words - stop_words
                        existing_words = existing_words - stop_words
                        
                        if len(new_words) > 0 and len(existing_words) > 0:
                            overlap = len(new_words & existing_words)
                            similarity = overlap / max(len(new_words), len(existing_words))
                            
                            # Also check if they share key content words (nouns/important terms)
                            # If both questions share 3+ important content words, likely duplicate
                            min_length_words = [w for w in new_words if len(w) > 4]  # Words longer than 4 chars
                            existing_min_length = [w for w in existing_words if len(w) > 4]
                            content_overlap = len(set(min_length_words) & set(existing_min_length))
                            
                            # If >55% word overlap OR 3+ content words overlap OR both ask about same key topic, consider duplicate
                            # Also check for key topic phrases that indicate same question
                            key_phrases_new = set()
                            key_phrases_existing = set()
                            
                            # Extract key phrases (2-3 word combinations) for topic matching
                            new_words_list = list(new_words)
                            existing_words_list = list(existing_words)
                            
                            for i in range(len(new_words_list) - 1):
                                if len(new_words_list[i]) > 4 and len(new_words_list[i+1]) > 4:
                                    key_phrases_new.add((new_words_list[i], new_words_list[i+1]))
                            
                            for i in range(len(existing_words_list) - 1):
                                if len(existing_words_list[i]) > 4 and len(existing_words_list[i+1]) > 4:
                                    key_phrases_existing.add((existing_words_list[i], existing_words_list[i+1]))
                            
                            phrase_overlap = len(key_phrases_new & key_phrases_existing)
                            
                            # More aggressive: >50% word overlap OR 3+ content words OR 2+ key phrases overlap
                            # Also check if they're asking about the same number/type of things (e.g., "deux rapports" vs "rapports")
                            same_topic_indicators = False
                            if content_overlap >= 2:
                                # Check if both questions contain similar number indicators or same key entities
                                number_words = {"un", "une", "deux", "trois", "quatre", "cinq", "premier", "deuxième", "troisième"}
                                new_has_number = any(nw in number_words for nw in new_words)
                                existing_has_number = any(ew in number_words for ew in existing_words)
                                
                                # If both have numbers and share 2+ content words, likely same topic
                                if new_has_number and existing_has_number and content_overlap >= 2:
                                    same_topic_indicators = True
                                
                                # Check for key topic words that indicate same question type
                                topic_keywords = {"rapport", "rapports", "exige", "exigence", "requis", "doit", "doivent", "qualité", "qualités", "compétence", "compétences", "canal", "canaux", "définit", "définition"}
                                new_has_topic = any(kw in new_words for kw in topic_keywords)
                                existing_has_topic = any(kw in existing_words for kw in topic_keywords)
                                
                                # If both share same topic keyword and 2+ content words, likely duplicate
                                if new_has_topic and existing_has_topic and content_overlap >= 2:
                                    # Check if they're asking about the same specific thing
                                    shared_topic_keywords = [kw for kw in topic_keywords if kw in new_words and kw in existing_words]
                                    if len(shared_topic_keywords) > 0:
                                        same_topic_indicators = True
                            
                            if similarity > 0.50 or (content_overlap >= 3 and len(min_length_words) > 0) or (phrase_overlap >= 2 and len(key_phrases_new) > 0) or same_topic_indicators:
                                is_duplicate = True
                                print(f"    Skipping duplicate question (similarity: {similarity:.2f}, content: {content_overlap}, phrases: {phrase_overlap}): {new_q.get('Question', '')[:60]}...")
                                break
                
                if not is_duplicate:
                    filtered_questions.append(new_q)
            
            # Add metadata to filtered questions
            for q in filtered_questions:
                q["module_num"] = module_num
                q["generated_at"] = datetime.now().isoformat()
                q["batch_num"] = batch_num + 1
            
            all_questions.extend(filtered_questions)
            if len(filtered_questions) < len(questions):
                print(f"    Generated {len(questions)} questions, filtered {len(questions) - len(filtered_questions)} duplicates, kept {len(filtered_questions)}")
            else:
                print(f"    Generated {len(questions)} questions")
            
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
    
    # Return questions and usage summary
    usage_summary = {
        "total_questions": len(all_questions),
        "batches": batches
    }
    return all_questions, usage_summary


def generate_short_answer_batch(
    course: str,
    module_num: int,
    count: int,
    supabase_url: str,
    supabase_key: str,
    prompt_template_path: Path,
    output_file: Path,
    batch_size: int = 5,
    previous_questions: str = ""
) -> Dict:
    """
    Generate short answer questions for a module.
    
    Args:
        module_num: Module number
        count: Number of questions to generate
        supabase_url: Supabase project URL
        supabase_key: Supabase service role key
        prompt_template_path: Path to prompt template
        output_file: Output JSON file path
        batch_size: Questions per batch
    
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
    
    print(f"Generating {count} short answer questions for Module {module_num}")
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
    
    # Generate questions
    questions, usage_summary = generate_questions_batch(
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
        "generated_count": len(questions),
        "requested_count": count,
        "generated_at": datetime.now().isoformat(),
        "questions": questions,
        "cost": cost_tracker.get_breakdown(),
        "usage": {
            "gpt5_mini_input_tokens": cost_tracker.gpt5_mini_input_tokens,
            "gpt5_mini_output_tokens": cost_tracker.gpt5_mini_output_tokens,
            "embedding_tokens": cost_tracker.embedding_tokens
        }
    }
    
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(output_data, indent=2, ensure_ascii=False), encoding='utf-8')
    
    print(f"\n[OK] Generated {len(questions)} questions")
    print(f"  Saved to: {output_file}")
    
    return output_data


def main():
    parser = argparse.ArgumentParser(description="Generate short answer questions using Supabase + GPT-5-mini")
    parser.add_argument("--course", required=True, help="Course name (e.g., ccvm_2)")
    parser.add_argument("--module", type=int, required=True, help="Module number")
    parser.add_argument("--count", type=int, required=True, help="Number of questions to generate")
    parser.add_argument("--supabase-url", help="Supabase URL (or set SUPABASE_URL env var)")
    parser.add_argument("--supabase-key", help="Supabase key (or set SUPABASE_KEY env var)")
    parser.add_argument("--prompt-template", default="core/prompts/short_answer/generate_short_answer.txt", help="Prompt template path")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--batch-size", type=int, default=5, help="Questions per batch")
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
            lock_path=output_dir / f'.generate_short_answer_{args.course}_module_{args.module}.lock',
            script_name='generate_short_answer_batch.py',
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
        generate_short_answer_batch(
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
