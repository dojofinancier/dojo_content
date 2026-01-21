#!/usr/bin/env python3
"""
Query existing CCVM/NEGP content in Supabase for each ERCI element.
This runs BEFORE ingestion to identify existing relevant content.

ERCI is the successor to CCVM, so many elements have similar content.
This step helps:
1. Identify what content already exists
2. Avoid duplicating work
3. Use existing content as a base for notes

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime
import numpy as np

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

import os

# Import utilities (handle both relative and absolute imports)
try:
    from .utils import LockFile, check_model_before_api_call, get_lock_path
except ImportError:
    # Fallback for direct script execution
    utils_path = Path(__file__).parent
    sys.path.insert(0, str(utils_path))
    from utils import LockFile, check_model_before_api_call, get_lock_path

SCRIPT_NAME = "query_existing_content"


def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """Calculate cosine similarity between two vectors."""
    vec1 = np.array(vec1, dtype=np.float32)
    vec2 = np.array(vec2, dtype=np.float32)
    dot_product = np.dot(vec1, vec2)
    norm1 = np.linalg.norm(vec1)
    norm2 = np.linalg.norm(vec2)
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return float(dot_product / (norm1 * norm2))


def search_existing_chunks(
    supabase: Client,
    openai_client: OpenAI,
    query_text: str,
    courses: List[str] = ["ccvm_2", "negp"],
    top_k: int = 20,
    similarity_threshold: float = 0.7
) -> List[Dict]:
    """
    Search existing CCVM/NEGP chunks using semantic search.
    
    Args:
        supabase: Supabase client
        openai_client: OpenAI client for embeddings
        query_text: Query text (element description + keywords)
        courses: List of courses to search (default: ["ccvm_2", "negp"])
        top_k: Number of chunks to return
        similarity_threshold: Minimum cosine similarity (0-1)
    
    Returns:
        List of relevant chunks with similarity scores
    """
    # Generate query embedding
    try:
        response = openai_client.embeddings.create(
            model="text-embedding-3-small",
            input=query_text
        )
        query_embedding = response.data[0].embedding
    except Exception as e:
        print(f"  ERROR: Failed to generate embedding: {e}", file=sys.stderr)
        return []
    
    # Query chunks from specified courses
    all_relevant_chunks = []
    
    for course in courses:
        try:
            # Fetch all chunks for this course
            # Note: We fetch all and compute similarity manually because:
            # 1. RPC function may not support multiple courses
            # 2. We want to filter by course and compute similarity
            result = supabase.table("chunks").select("*").eq("course", course).execute()
            
            if not result.data:
                continue
            
            # Compute similarity for each chunk
            for chunk in result.data:
                chunk_embedding = chunk.get("embedding")
                if not chunk_embedding:
                    continue
                
                # Handle different embedding formats
                if isinstance(chunk_embedding, str):
                    try:
                        # Try parsing as JSON array
                        import json
                        chunk_embedding = json.loads(chunk_embedding)
                    except:
                        # Try parsing as space-separated or comma-separated
                        chunk_embedding = [float(x) for x in chunk_embedding.replace('[', '').replace(']', '').split(',')]
                
                # Calculate cosine similarity
                similarity = cosine_similarity(query_embedding, chunk_embedding)
                
                if similarity >= similarity_threshold:
                    chunk_with_similarity = {
                        **chunk,
                        "similarity_score": similarity,
                        "source_course": course
                    }
                    all_relevant_chunks.append(chunk_with_similarity)
        
        except Exception as e:
            print(f"  WARNING: Failed to query course {course}: {e}", file=sys.stderr)
            continue
    
    # Sort by similarity (highest first) and return top_k
    all_relevant_chunks.sort(key=lambda x: x.get("similarity_score", 0), reverse=True)
    
    return all_relevant_chunks[:top_k]


def main():
    parser = argparse.ArgumentParser(description="Query existing CCVM/NEGP content for ERCI elements")
    parser.add_argument("--syllabus", required=True, help="Path to syllabus_elements.json")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--element", help="Process only specific element (e.g., '1.1')")
    parser.add_argument("--existing-courses", nargs="+", default=["ccvm_2", "negp"], help="Courses to search (default: ccvm_2 negp)")
    parser.add_argument("--top-k", type=int, default=20, help="Number of chunks to retrieve per element")
    parser.add_argument("--similarity-threshold", type=float, default=0.7, help="Minimum similarity score (0-1)")
    
    args = parser.parse_args()
    
    syllabus_path = Path(args.syllabus)
    output_path = Path(args.output)
    
    if not syllabus_path.exists():
        print(f"Error: Syllabus file not found: {syllabus_path}", file=sys.stderr)
        sys.exit(1)
    
    # Get Supabase credentials
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    
    if not supabase_url or not supabase_key:
        print("Error: SUPABASE_URL and SUPABASE_KEY must be set in environment", file=sys.stderr)
        sys.exit(1)
    
    supabase = create_client(supabase_url, supabase_key)
    
    # Get OpenAI client
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        print("Error: OPENAI_API_KEY not set in environment", file=sys.stderr)
        sys.exit(1)
    openai_client = OpenAI(api_key=openai_key)
    
    # Check for lock file
    lock_path = get_lock_path(SCRIPT_NAME, output_path.parent)
    lock = LockFile(lock_path, SCRIPT_NAME)
    
    if not lock.acquire():
        print(f"Error: Script already running. Lock file: {lock_path}", file=sys.stderr)
        sys.exit(1)
    
    try:
        # Load syllabus
        with open(syllabus_path, 'r', encoding='utf-8') as f:
            syllabus_data = json.load(f)
        
        elements = syllabus_data.get("elements", [])
        
        # Filter to specific element if requested
        if args.element:
            elements = [e for e in elements if e.get("element_id") == args.element]
            if not elements:
                print(f"Error: Element {args.element} not found", file=sys.stderr)
                sys.exit(1)
        
        print(f"Querying existing content for {len(elements)} element(s)...")
        print(f"Searching courses: {', '.join(args.existing_courses)}")
        print(f"Similarity threshold: {args.similarity_threshold}")
        print(f"Top K: {args.top_k}\n")
        
        results = []
        
        for i, element in enumerate(elements, 1):
            element_id = element.get("element_id", "unknown")
            element_title = element.get("title", "")
            element_description = element.get("description", "")
            keywords_fr = element.get("keywords_fr", [])
            keywords_en = element.get("keywords_en", [])
            
            # Build query from element description and keywords
            query_parts = [element_description]
            query_parts.extend(keywords_fr[:5])
            query_parts.extend(keywords_en[:5])
            query_text = " ".join(query_parts)
            
            print(f"[{i}/{len(elements)}] Element {element_id}: {element_title[:60]}...")
            
            try:
                # Search existing chunks
                chunks = search_existing_chunks(
                    supabase,
                    openai_client,
                    query_text,
                    courses=args.existing_courses,
                    top_k=args.top_k,
                    similarity_threshold=args.similarity_threshold
                )
                
                print(f"  Found {len(chunks)} relevant chunks")
                
                if chunks:
                    avg_similarity = sum(c.get("similarity_score", 0) for c in chunks) / len(chunks)
                    max_similarity = max(c.get("similarity_score", 0) for c in chunks)
                    print(f"    Avg similarity: {avg_similarity:.3f}, Max: {max_similarity:.3f}")
                    
                    # Count by course
                    by_course = {}
                    for chunk in chunks:
                        course = chunk.get("source_course", "unknown")
                        by_course[course] = by_course.get(course, 0) + 1
                    print(f"    By course: {by_course}")
                
                # Store results
                result = {
                    "element_id": element_id,
                    "element_title": element_title,
                    "query_text": query_text,
                    "chunks_found": len(chunks),
                    "chunks": [
                        {
                            "chunk_id": chunk.get("id"),
                            "course": chunk.get("source_course"),
                            "module_num": chunk.get("module_num"),
                            "chunk_index": chunk.get("chunk_index"),
                            "chunk_text": chunk.get("chunk_text", "")[:500],  # Preview only
                            "similarity_score": round(chunk.get("similarity_score", 0), 4),
                            "metadata": chunk.get("metadata", {})
                        }
                        for chunk in chunks
                    ],
                    "summary": {
                        "avg_similarity": round(sum(c.get("similarity_score", 0) for c in chunks) / len(chunks), 4) if chunks else 0,
                        "max_similarity": round(max(c.get("similarity_score", 0) for c in chunks), 4) if chunks else 0,
                        "by_course": {course: sum(1 for c in chunks if c.get("source_course") == course) for course in args.existing_courses}
                    }
                }
                
                results.append(result)
                
            except Exception as e:
                print(f"  ERROR: Search failed: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc()
                results.append({
                    "element_id": element_id,
                    "element_title": element_title,
                    "error": str(e),
                    "chunks_found": 0,
                    "chunks": []
                })
                continue
        
        # Save results
        output_data = {
            "course": args.course,
            "queried_at": datetime.now().isoformat(),
            "existing_courses_searched": args.existing_courses,
            "similarity_threshold": args.similarity_threshold,
            "top_k": args.top_k,
            "total_elements": len(elements),
            "elements_with_content": sum(1 for r in results if r.get("chunks_found", 0) > 0),
            "results": results
        }
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        print(f"\n[OK] Queried {len(elements)} elements")
        print(f"[OK] Found content for {output_data['elements_with_content']} elements")
        print(f"[OK] Saved to: {output_path}")
        
        # Summary statistics
        total_chunks = sum(r.get("chunks_found", 0) for r in results)
        if total_chunks > 0:
            print(f"\nTotal chunks found: {total_chunks}")
            print(f"Average chunks per element: {total_chunks / len(elements):.1f}")
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
