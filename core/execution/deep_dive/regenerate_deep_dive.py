#!/usr/bin/env python3
"""
Regenerate rejected deep dive questions with feedback.
Uses Supabase semantic search (FREE on free tier) and GPT-5-mini.
Better quality than keyword matching due to semantic similarity.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import sys
import time
import re
from pathlib import Path
from typing import Dict, List
from datetime import datetime

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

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
    """Query Supabase for relevant chunks using semantic search."""
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        raise ValueError("OPENAI_API_KEY not set")
    
    openai_client = OpenAI(api_key=openai_key)
    response = openai_client.embeddings.create(
        model="text-embedding-3-small",
        input=query_text
    )
    query_embedding = response.data[0].embedding
    
    # Query Supabase
    all_chunks = supabase.table("chunks").select("*").eq("course", course).eq("module_num", module_num).execute()
    
    if not all_chunks.data:
        return []
    
    # Calculate cosine similarity manually
    import numpy as np
    query_vec = np.array(query_embedding, dtype=np.float32)
    chunks_with_similarity = []
    
    for chunk in all_chunks.data:
        if chunk.get("embedding"):
            embedding = chunk["embedding"]
            if isinstance(embedding, str):
                try:
                    embedding = json.loads(embedding)
                except:
                    embedding = embedding.strip('[]').split(',')
                    embedding = [float(x.strip()) for x in embedding]
            
            chunk_vec = np.array(embedding, dtype=np.float32)
            dot_product = np.dot(query_vec, chunk_vec)
            norm_query = np.linalg.norm(query_vec)
            norm_chunk = np.linalg.norm(chunk_vec)
            if norm_query > 0 and norm_chunk > 0:
                similarity = dot_product / (norm_query * norm_chunk)
                chunks_with_similarity.append((similarity, chunk))
    
    chunks_with_similarity.sort(reverse=True, key=lambda x: x[0])
    return [chunk for _, chunk in chunks_with_similarity[:top_k]]


def regenerate_question(
    rejected_question: Dict,
    relevant_chunks: List[str],
    prompt_template: str,
    openai_client: OpenAI,
    model: str = "gpt-5-mini",
    cost_tracker=None
) -> Dict:
    """Regenerate a rejected deep dive question with feedback."""
    ai_validation = rejected_question.get("ai_validation", {})
    feedback = ai_validation.get("feedback", "")
    original_question = rejected_question.get("question", {})
    
    context = "\n\n".join([
        f"[Chunk {i+1}]\n{chunk}"
        for i, chunk in enumerate(relevant_chunks)
    ])
    
    prompt = prompt_template.format(
        original_instructions=original_question.get("Instructions", ""),
        original_topic=original_question.get("Topic", ""),
        original_question1=original_question.get("Question1", ""),
        original_question2=original_question.get("Question2", ""),
        original_question3=original_question.get("Question3", ""),
        feedback=feedback,
        module=original_question.get("Module", ""),
        context=context
    )
    
    try:
        response = openai_client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": "Vous êtes un expert dans la création de questions approfondies (deep dive) pour les examens de finance réglementaire canadienne (CCVM). Utilisez le feedback fourni pour améliorer la question approfondie. Répondez uniquement en JSON valide."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            response_format={"type": "json_object"}
        )
        
        result = json.loads(response.choices[0].message.content)
        regenerated = result.get("deep_dive", {})
        
        if cost_tracker and response.usage:
            cost_tracker.add_chat_completion({
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens
            })
        
        regenerated["module_num"] = original_question.get("module_num")
        regenerated["regenerated_at"] = datetime.now().isoformat()
        regenerated["original_question_id"] = rejected_question.get("question_id")
        
        return regenerated
        
    except Exception as e:
        print(f"  ERROR regenerating question: {e}", file=sys.stderr)
        return None


def regenerate_rejected_questions(
    rejected_file: str,
    supabase_url: str,
    supabase_key: str,
    prompt_template_path: Path,
    output_file: Path,
    course: str = None,
    model: str = "gpt-5-mini",
    cost_tracker=None
) -> Dict:
    """Regenerate rejected deep dive questions with feedback using Supabase semantic search."""
    supabase: Client = create_client(supabase_url, supabase_key)
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        raise ValueError("OPENAI_API_KEY not set in environment")
    openai_client = OpenAI(api_key=openai_key)
    
    if cost_tracker is None:
        import sys
        cost_tracker_path = Path(__file__).parent / "cost_tracker.py"
        import importlib.util
        spec = importlib.util.spec_from_file_location("cost_tracker", cost_tracker_path)
        cost_tracker_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cost_tracker_module)
        CostTracker = cost_tracker_module.CostTracker
        cost_tracker = CostTracker()
    
    with open(rejected_file, 'r', encoding='utf-8') as f:
        rejected_data = json.load(f)
    
    rejected_questions = rejected_data.get("rejected_questions", [])
    
    if not rejected_questions:
        print("No rejected questions to regenerate")
        return {"regenerated": [], "total": 0}
    
    if not course:
        first_q = rejected_questions[0] if rejected_questions else {}
        course = first_q.get("course", "ccvm_2")
    
    if not prompt_template_path.exists():
        raise FileNotFoundError(f"Prompt template not found: {prompt_template_path}")
    prompt_template = prompt_template_path.read_text(encoding='utf-8')
    
    print(f"Regenerating {len(rejected_questions)} rejected deep dive questions...")
    
    regenerated = []
    
    for i, rejected_q in enumerate(rejected_questions, 1):
        print(f"  Regenerating {i}/{len(rejected_questions)}...")
        
        original_q = rejected_q.get("question", {})
        topic = original_q.get("Topic", "")
        module_str = original_q.get("Module", "")
        
        module_match = re.match(r"^Module\s+(\d+)$", module_str, re.IGNORECASE)
        if not module_match:
            print(f"    WARNING: Could not extract module number from '{module_str}', skipping", file=sys.stderr)
            continue
        
        module_num = int(module_match.group(1))
        
        relevant_chunks_data = query_supabase_chunks(supabase, course, module_num, topic, top_k=5)
        
        if not relevant_chunks_data:
            print(f"    WARNING: No chunks found for Module {module_num}, skipping", file=sys.stderr)
            continue
        
        relevant_chunks = [chunk.get("chunk_text", "") for chunk in relevant_chunks_data if chunk.get("chunk_text")]
        
        if not relevant_chunks:
            print(f"    WARNING: No chunk text found, skipping", file=sys.stderr)
            continue
        
        new_question = regenerate_question(
            rejected_q,
            relevant_chunks,
            prompt_template,
            openai_client,
            model,
            cost_tracker
        )
        
        if new_question:
            regenerated.append(new_question)
            print(f"    ✓ Regenerated")
        else:
            print(f"    ✗ Failed to regenerate")
        
        time.sleep(0.2)
    
    output_data = {
        "total_rejected": len(rejected_questions),
        "regenerated_count": len(regenerated),
        "regenerated_at": datetime.now().isoformat(),
        "questions": regenerated
    }
    
    if cost_tracker:
        output_data["cost"] = cost_tracker.get_breakdown()
        output_data["usage"] = {
            "gpt5_mini_input_tokens": cost_tracker.gpt5_mini_input_tokens,
            "gpt5_mini_output_tokens": cost_tracker.gpt5_mini_output_tokens
        }
    
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(
        json.dumps(output_data, indent=2, ensure_ascii=False),
        encoding='utf-8'
    )
    
    print(f"\n✓ Regenerated {len(regenerated)}/{len(rejected_questions)} deep dive questions")
    print(f"  Saved to: {output_file}")
    
    return output_data


def main():
    parser = argparse.ArgumentParser(description="Regenerate rejected deep dive questions with feedback using Supabase")
    parser.add_argument("--rejected-file", required=True, help="Path to rejected questions JSON")
    parser.add_argument("--supabase-url", help="Supabase URL (or set SUPABASE_URL env var)")
    parser.add_argument("--supabase-key", help="Supabase key (or set SUPABASE_KEY env var)")
    parser.add_argument("--prompt-template", default="core/prompts/deep_dive/regenerate_deep_dive.txt", help="Prompt template path")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--course", help="Course name (extracted from rejected questions if not provided)")
    parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use")
    
    args = parser.parse_args()
    
    supabase_url = args.supabase_url or os.getenv("SUPABASE_URL")
    supabase_key = args.supabase_key or os.getenv("SUPABASE_KEY")
    
    if not supabase_url or not supabase_key:
        print("Error: Supabase URL and key required", file=sys.stderr)
        sys.exit(1)
    
    workspace_root = Path(__file__).parent.parent.parent.parent
    prompt_template_path = workspace_root / args.prompt_template
    output_file = Path(args.output)
    
    try:
        regenerate_rejected_questions(
            args.rejected_file,
            supabase_url,
            supabase_key,
            prompt_template_path,
            output_file,
            course=args.course,
            model=args.model
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
