#!/usr/bin/env python3
"""
Compute coverage scores for each element.
Calculates how well sources cover each syllabus element.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime
from collections import defaultdict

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

# Try to load dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import os

# Import utilities (handle both relative and absolute imports)
try:
    from .utils import LockFile, get_lock_path
except ImportError:
    # Fallback for direct script execution
    utils_path = Path(__file__).parent
    sys.path.insert(0, str(utils_path))
    from utils import LockFile, get_lock_path

SCRIPT_NAME = "compute_coverage"


def semantic_search_chunks(supabase: Client, openai_client: OpenAI, query_text: str, element_id: str, course: str = "erci", top_k: int = 50) -> List[Dict]:
    """
    Search for chunks relevant to an element using semantic search.
    
    Queries both:
    - primary_store_chunks (ERCI sources) - filtered by element via chunk_elements junction table
    - chunks (CCVM/NEGP existing content) - no element filter (they're course-specific)
    
    Uses element description + keywords as query.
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
    
    all_relevant_chunks = []
    
    # Query primary_store_chunks (ERCI sources) - use RPC function with element filter
    try:
        result = supabase.rpc(
            "match_primary_store_chunks",
            {
                "query_embedding": query_embedding,
                "match_course": course,
                "match_element_id": element_id,  # Filter by element via chunk_elements junction table
                "match_tier": None,
                "match_threshold": 0.7,
                "match_count": top_k
            }
        ).execute()
        
        if result.data:
            all_relevant_chunks.extend(result.data)
        
    except Exception as e:
        print(f"  WARNING: PrimaryStore RPC call failed, using fallback: {e}", file=sys.stderr)
    
    # Always use fallback: query via junction table (more reliable than RPC)
    # Get chunk_ids linked to this element
    try:
        linked_chunks = supabase.table("chunk_elements").select("chunk_id").eq("element_id", element_id).execute()
        chunk_ids = [c["chunk_id"] for c in (linked_chunks.data or [])]
        
        if chunk_ids:
            # Query chunks by IDs directly (no similarity filtering, but we have the chunks)
            # Split into batches if needed (Supabase may have limits)
            batch_size = 100
            for i in range(0, min(len(chunk_ids), top_k), batch_size):
                batch_ids = chunk_ids[i:i + batch_size]
                chunks_result = supabase.table("primary_store_chunks").select("*").in_("chunk_id", batch_ids).execute()
                if chunks_result.data:
                    # Add similarity_score of 1.0 (we know they're linked to this element)
                    for chunk in chunks_result.data:
                        chunk["similarity_score"] = 1.0
                    all_relevant_chunks.extend(chunks_result.data)
    except Exception as fallback_error:
        print(f"  WARNING: Fallback query failed: {fallback_error}", file=sys.stderr)
    
    # Query chunks (CCVM/NEGP) - no element filter needed (they're course-specific)
    try:
        # Use match_chunks RPC for CCVM/NEGP
        for existing_course in ["ccvm_2", "negp"]:
            try:
                result = supabase.rpc(
                    "match_chunks",
                    {
                        "query_embedding": query_embedding,
                        "match_course": existing_course,
                        "match_module": None,  # No module filter
                        "match_threshold": 0.7,
                        "match_count": top_k // 2  # Split between courses
                    }
                ).execute()
                
                if result.data:
                    all_relevant_chunks.extend(result.data)
            except:
                continue
    except Exception as e:
        print(f"  WARNING: CCVM/NEGP query failed: {e}", file=sys.stderr)
    
    return all_relevant_chunks[:top_k]


def calculate_coverage_score(element: Dict, chunks: List[Dict], sources: List[Dict]) -> Dict:
    """
    Calculate coverage score for an element.
    
    Coverage = weighted_average(
        keyword_hits,        # Do chunks contain element keywords?
        semantic_similarity,  # Embedding similarity to element description
        tier_diversity,      # Mix of A/B/C sources
        text_volume         # Sufficient content volume
    )
    """
    if not chunks:
        return {
            "coverage_score": 0,
            "status": "needs_sources",
            "keyword_hits": 0,
            "semantic_similarity": 0,
            "tier_diversity": 0,
            "text_volume": 0,
            "source_count": len(sources),
            "chunk_count": 0
        }
    
    # Keyword hits - count unique keywords found (not total hits)
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])
    all_keywords = keywords_fr + keywords_en
    
    keywords_found = set()
    total_text = ""
    for chunk in chunks:
        # Handle both chunk formats: chunk_text (primary_store_chunks) or text (chunks)
        text = (chunk.get("chunk_text") or chunk.get("text") or "").lower()
        if text:
            total_text += text + " "
            for keyword in all_keywords:
                if keyword and keyword.lower() in text:
                    keywords_found.add(keyword.lower())
    
    # Keyword score: percentage of keywords found (0-100 scale, then convert to 0-10)
    keyword_coverage = len(keywords_found) / max(len(all_keywords), 1) if all_keywords else 0
    keyword_score = keyword_coverage * 10  # Scale to 0-10
    
    # Semantic similarity - based on chunk count and quality
    # Good coverage: 20+ chunks, excellent: 40+ chunks
    if len(chunks) >= 40:
        semantic_score = 10
    elif len(chunks) >= 30:
        semantic_score = 9
    elif len(chunks) >= 20:
        semantic_score = 8
    elif len(chunks) >= 10:
        semantic_score = 6
    else:
        semantic_score = min(len(chunks) / 10 * 6, 6)
    
    # Tier diversity - reward high-quality sources and diversity
    tier_counts = defaultdict(int)
    for source in sources:
        tier = source.get("tier", "C")
        tier_counts[tier] += 1
    
    tier_a_count = tier_counts.get("A", 0)
    tier_b_count = tier_counts.get("B", 0)
    tier_c_count = tier_counts.get("C", 0)
    
    # Tier diversity scoring (0-10 scale):
    # - Tier A sources are most valuable: 2.5 points each (max 7.5 for 3+ Tier A)
    # - Tier B sources: 1.5 points each (max 3 points)
    # - Tier C sources: 0.5 points each (max 1 point)
    # - Bonus for having multiple tiers (diversity)
    tier_diversity_score = min(tier_a_count * 2.5, 7.5)  # Max 7.5 for Tier A
    tier_diversity_score += min(tier_b_count * 1.5, 3)  # Max 3 for Tier B
    tier_diversity_score += min(tier_c_count * 0.5, 1)  # Max 1 for Tier C
    
    # Diversity bonus: having multiple tiers is good
    tiers_present = sum(1 for count in [tier_a_count, tier_b_count, tier_c_count] if count > 0)
    if tiers_present >= 2:
        tier_diversity_score += 1  # Bonus for diversity
    
    tier_diversity_score = min(tier_diversity_score, 10)  # Cap at 10
    
    # Text volume - more generous thresholds
    total_chars = len(total_text)
    # Target: 15,000 chars for good coverage, 30,000+ for excellent
    if total_chars >= 30000:
        text_volume_score = 10
    elif total_chars >= 20000:
        text_volume_score = 9
    elif total_chars >= 15000:
        text_volume_score = 8
    elif total_chars >= 10000:
        text_volume_score = 6
    elif total_chars >= 5000:
        text_volume_score = 4
    else:
        text_volume_score = min(total_chars / 5000 * 4, 4)
    
    # Source count bonus (having multiple sources is valuable)
    # 3+ sources = good, 5+ = excellent
    if len(sources) >= 5:
        source_count_score = 2
    elif len(sources) >= 3:
        source_count_score = 1.5
    elif len(sources) >= 2:
        source_count_score = 1
    else:
        source_count_score = 0.5
    
    # Weighted average (adjusted weights to better reflect quality)
    coverage_score = (
        keyword_score * 0.20 +      # 20% - keyword coverage
        semantic_score * 0.25 +      # 25% - chunk count/quality
        tier_diversity_score * 0.30 + # 30% - source quality (most important)
        text_volume_score * 0.20 +    # 20% - content volume
        source_count_score * 0.05     # 5% - source count bonus
    )
    
    # Scale to 0-100
    coverage_score = coverage_score * 10
    
    # Determine status
    if coverage_score >= 80:
        status = "covered"
    elif coverage_score >= 50:
        status = "partial"
    else:
        status = "needs_sources"
    
    return {
        "coverage_score": round(coverage_score, 1),
        "status": status,
        "keyword_hits": len(keywords_found),
        "keywords_found": len(keywords_found),
        "keywords_total": len(all_keywords),
        "keyword_coverage": round(keyword_coverage * 100, 1),
        "semantic_similarity": round(semantic_score, 1),
        "tier_diversity": round(tier_diversity_score, 1),
        "text_volume": total_chars,
        "source_count": len(sources),
        "chunk_count": len(chunks),
        "tier_distribution": dict(tier_counts)
    }


def main():
    parser = argparse.ArgumentParser(description="Compute coverage scores for elements")
    parser.add_argument("--syllabus", required=True, help="Path to syllabus_elements.json")
    parser.add_argument("--sources", required=True, help="Path to sources_selected.json")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--element", help="Process only specific element (e.g., '1.1')")
    
    args = parser.parse_args()
    
    syllabus_path = Path(args.syllabus)
    sources_path = Path(args.sources)
    output_path = Path(args.output)
    
    if not syllabus_path.exists():
        print(f"Error: Syllabus file not found: {syllabus_path}", file=sys.stderr)
        sys.exit(1)
    
    if not sources_path.exists():
        print(f"Error: Sources file not found: {sources_path}", file=sys.stderr)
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
        print("Error: OPENAI_API_KEY must be set in environment", file=sys.stderr)
        sys.exit(1)
    openai_client = OpenAI(api_key=openai_key)
    
    # Check for lock file to prevent concurrent execution
    lock_path = get_lock_path(SCRIPT_NAME, output_path.parent)
    lock = LockFile(lock_path, SCRIPT_NAME)
    
    if not lock.acquire():
        print(f"Error: Script already running. Lock file: {lock_path}", file=sys.stderr)
        sys.exit(1)
    
    try:
            # Load data
            with open(syllabus_path, 'r', encoding='utf-8') as f:
                syllabus_data = json.load(f)
            
            with open(sources_path, 'r', encoding='utf-8') as f:
                sources_data = json.load(f)
            
            # Handle both formats: sources_selected or validated_sources
            sources_list = sources_data.get("sources_selected", sources_data.get("validated_sources", []))
            # If using validated_sources, filter to only approved sources
            if "validated_sources" in sources_data:
                sources_list = [
                    s for s in sources_list 
                    if s.get("relevance_validation", {}).get("is_relevant", False) == True
                ]
            
            elements = syllabus_data.get("elements", [])
            sources = sources_list
            
            # Filter to specific element if requested
            if args.element:
                elements = [e for e in elements if e.get("element_id") == args.element]
                sources = [s for s in sources if s.get("element_id") == args.element]
                if not elements:
                    print(f"Error: Element {args.element} not found", file=sys.stderr)
                    sys.exit(1)
            else:
                # If no element specified, filter to test elements that have chunks in database
                # Get all elements that have chunks linked
                try:
                    linked_elements = supabase.table("chunk_elements").select("element_id").execute()
                    element_ids_with_chunks = set(c["element_id"] for c in (linked_elements.data or []))
                    print(f"[INFO] Found {len(element_ids_with_chunks)} elements with chunks in database: {sorted(element_ids_with_chunks)}")
                    
                    # Try to get elements from database if not in JSON file
                    elements_from_db = []
                    for element_id in element_ids_with_chunks:
                        # Check if element exists in loaded elements
                        existing = next((e for e in elements if e.get("element_id") == element_id), None)
                        if not existing:
                            # Try to get from database
                            try:
                                db_element = supabase.table("syllabus_elements").select("*").eq("element_id", element_id).execute()
                                if db_element.data:
                                    elements_from_db.append(db_element.data[0])
                            except:
                                pass
                    
                    # Combine elements from JSON and database
                    elements = [e for e in elements if e.get("element_id") in element_ids_with_chunks]
                    elements.extend(elements_from_db)
                    
                    element_ids_found = sorted([e.get('element_id') for e in elements])
                    print(f"[INFO] Processing {len(elements)} elements with chunks: {element_ids_found}")
                    if len(element_ids_with_chunks) > len(elements):
                        missing = sorted(element_ids_with_chunks - set(element_ids_found))
                        print(f"[WARNING] {len(missing)} elements with chunks not found: {missing}")
                except Exception as filter_error:
                    print(f"  WARNING: Could not filter elements: {filter_error}", file=sys.stderr)
                    # If query fails, process all elements
            
            # Group sources by element
            sources_by_element = defaultdict(list)
            for source in sources:
                element_id = source.get("element_id")
                if element_id:
                    sources_by_element[element_id].append(source)
            
            print(f"Computing coverage for {len(elements)} element(s)...\n")
            
            coverage_results = []
            
            for i, element in enumerate(elements, 1):
                element_id = element.get("element_id", "unknown")
                element_sources = sources_by_element.get(element_id, [])
                
                print(f"[{i}/{len(elements)}] Element {element_id}: {len(element_sources)} sources")
                
                # Build query from element description and keywords
                description = element.get("description", "")
                keywords_fr = ' '.join(element.get("keywords_fr", [])[:5])
                query_text = f"{description} {keywords_fr}"
                
                # Search for relevant chunks
                try:
                    chunks = semantic_search_chunks(supabase, openai_client, query_text, element_id, args.course, top_k=50)
                    print(f"  Found {len(chunks)} relevant chunks")
                except Exception as e:
                    print(f"  ERROR: Search failed: {e}", file=sys.stderr)
                    chunks = []
                
                # Calculate coverage
                coverage = calculate_coverage_score(element, chunks, element_sources)
                coverage["element_id"] = element_id
                
                # Update element status
                element["coverage_score"] = coverage["coverage_score"]
                element["status"] = coverage["status"]
                
                coverage_results.append(coverage)
                
                print(f"  Coverage: {coverage['coverage_score']:.1f}/100 ({coverage['status']})")
                print(f"    Sources: {coverage['source_count']}, Chunks: {coverage['chunk_count']}")
                print(f"    Tiers: {coverage.get('tier_distribution', {})}")
            
            # Save coverage report
            coverage_report = {
                "course": args.course,
                "computed_at": datetime.now().isoformat(),
                "total_elements": len(elements),
                "elements_covered": sum(1 for c in coverage_results if c["status"] == "covered"),
                "elements_partial": sum(1 for c in coverage_results if c["status"] == "partial"),
                "elements_needs_sources": sum(1 for c in coverage_results if c["status"] == "needs_sources"),
                "coverage_results": coverage_results
            }
            
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(coverage_report, f, indent=2, ensure_ascii=False)
            
            # Update syllabus file with new statuses
            syllabus_data["elements"] = elements
            syllabus_data["updated_at"] = datetime.now().isoformat()
            with open(syllabus_path, 'w', encoding='utf-8') as f:
                json.dump(syllabus_data, f, indent=2, ensure_ascii=False)
            
            # Update database with status and coverage scores
            try:
                for element in elements:
                    coverage_score = element.get("coverage_score")
                # Ensure coverage_score is integer (database expects integer)
                if coverage_score is not None:
                    try:
                        # Round to nearest integer
                        coverage_score = int(round(float(coverage_score)))
                    except (ValueError, TypeError):
                        coverage_score = None
                
                db_update = {
                    "element_id": element.get("element_id"),
                    "status": element.get("status"),
                    "updated_at": datetime.now().isoformat()
                }
                # Only add coverage_score if it's a valid integer
                if coverage_score is not None:
                    db_update["coverage_score"] = coverage_score
                    
                    supabase.table("syllabus_elements").update(db_update).eq("element_id", element.get("element_id")).execute()
                print(f"[OK] Updated database with status and coverage scores")
            except Exception as e:
                print(f"  Warning: Database update failed: {e}", file=sys.stderr)
            
            print(f"\n[OK] Computed coverage for {len(elements)} elements")
            print(f"[OK] Covered: {coverage_report['elements_covered']}")
            print(f"[OK] Partial: {coverage_report['elements_partial']}")
            print(f"[FAILED] Needs sources: {coverage_report['elements_needs_sources']}")
            print(f"[OK] Saved to: {output_path}")
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
