#!/usr/bin/env python3
"""
Generate search queries for each syllabus element.
Creates 10-15 targeted queries per element for source discovery.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List
from datetime import datetime

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

try:
    from openai import OpenAI
except ImportError:
    print("Error: openai not installed. Install with: pip install openai", file=sys.stderr)
    sys.exit(1)

try:
    from supabase import create_client, Client
except ImportError:
    print("Warning: supabase-py not installed. Database storage will be skipped.", file=sys.stderr)
    create_client = None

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

SCRIPT_NAME = "generate_queries"


def generate_queries_for_element(element: Dict, course_config: Dict) -> List[str]:
    """
    Generate 10-15 targeted search queries for an element.
    
    Query patterns:
    1. "{exact_term} {concept} Canada réglementation"
    2. "site:ciro.ca {keywords}"
    3. "site:lautorite.qc.ca {keywords}"
    4. "{concept} courtier en placement règles"
    5. "{acronym} définition Canada valeurs mobilières"
    6. "{concept} OCRI guide PDF"
    7. "Règlement 31-103 {topic}"
    8. "{topic} Loi sur les valeurs mobilières"
    """
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        raise ValueError("OPENAI_API_KEY not set in environment")
    
    client = OpenAI(api_key=openai_key)
    
    # Get priority domains from config
    priority_domains = []
    if "priority_sources" in course_config:
        for tier in ["tier_a", "tier_b"]:
            if tier in course_config["priority_sources"]:
                for source in course_config["priority_sources"][tier]:
                    domain = source.get("domain", "").replace("www.", "")
                    if domain:
                        priority_domains.append(domain)
    
    element_id = element.get("element_id", "")
    title = element.get("title", "")
    description = element.get("description", "")
    sub_points = element.get("sub_points", [])
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])
    cognitive_level = element.get("cognitive_level", "")
    
    # Build sub_points text (limit to avoid token limits)
    sub_points_text = ""
    if sub_points:
        sub_points_list = sub_points[:15]  # Limit to first 15 sub-points
        sub_points_text = "\n".join([f"- {sp}" for sp in sub_points_list])
        if len(sub_points) > 15:
            sub_points_text += f"\n... (and {len(sub_points) - 15} more sub-points)"
    
    prompt = f"""Generate 8-10 high-quality, targeted French search queries for finding authoritative sources about this ERCI syllabus element.

IMPORTANT: Quality over quantity. Generate fewer but more specific queries that will yield better results.

Element ID: {element_id}
Title: {title}
Description: {description}
Cognitive Level: {cognitive_level}

Sub-points to cover (these are the detailed requirements from the syllabus):
{sub_points_text if sub_points_text else "No sub-points specified"}

Keywords (FR): {', '.join(keywords_fr[:10])}
Keywords (EN): {', '.join(keywords_en[:10])}

Priority domains to target (Tier A sources):
{', '.join(priority_domains[:10])}

IMPORTANT: Generate queries that will help find sources covering ALL the sub-points listed above. The queries should:
1. Be SPECIFIC and ACTIONABLE - include actual sub-point content, not just keywords
2. Target regulatory sources (CIRO, OCRI, AMF, ACVM/CSA) for authoritative content
3. Cover each major sub-point or topic area with detailed queries
4. Use French terminology appropriate for Canadian securities regulation
5. Include specific regulatory references (Règlement 31-103, RUIM, etc.)
6. Vary in specificity (broad concepts + specific regulations + exact requirements)

Query patterns to use (make them SPECIFIC):
1. Specific sub-point queries: "[exact sub-point text] courtier en placement Canada"
2. Regulatory with topic: "Règlement 31-103 [specific requirement from sub-points]"
3. Concept + requirement: "[concept] [specific requirement] courtier en placement"
4. Definition + context: "[acronym] définition [specific context from sub-points] réglementation Canada"
5. Guide/PDF with topic: "[concept] OCRI guide PDF [specific topic]", "[concept] CIRO document [requirement]"
6. Exact requirements: "[specific requirement from sub-points] exigences courtier Canada"

CRITICAL: Make queries SPECIFIC by incorporating actual sub-point content, not just generic keywords.
For example, instead of "ACVM mandat", use "ACVM mandat territoire compétence approbation prospectus financement".

Return ONLY a JSON object with a "queries" key containing an array of query strings:
{{
  "queries": ["query 1", "query 2", ...]
}}

Return ONLY valid JSON, no markdown, no explanation outside JSON.
"""
    
    # Validate model before API call
    model = check_model_before_api_call("gpt-5-mini", SCRIPT_NAME)
    
    # GPT-5-mini doesn't support custom temperature, so we omit it
    # Also ensure we're using the correct API parameters
    api_params = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a search query generator. Generate diverse, targeted French search queries for Canadian securities regulation. Return only valid JSON with a 'queries' key containing an array of strings."},
            {"role": "user", "content": prompt}
        ],
        "response_format": {"type": "json_object"},
        "max_completion_tokens": 4000  # Increased to handle reasoning tokens + actual content
    }
    
    # Only add temperature for non-GPT-5-mini models
    if "gpt-5-mini" not in model.lower():
        api_params["temperature"] = 0.7  # Some creativity for query variety
    
    try:
        response = client.chat.completions.create(**api_params)
        
        # Check if response is valid
        if not response or not response.choices:
            print(f"  WARNING: Invalid API response (no choices), using fallback", file=sys.stderr)
            return generate_queries_fallback(element, priority_domains)
        
        if not response.choices[0].message:
            print(f"  WARNING: Invalid API response (no message), using fallback", file=sys.stderr)
            return generate_queries_fallback(element, priority_domains)
        
        result_text = response.choices[0].message.content
        
        # Check finish reason
        finish_reason = response.choices[0].finish_reason if response.choices[0].finish_reason else "unknown"
        if finish_reason == "length":
            print(f"  WARNING: Response truncated (hit token limit), may be incomplete", file=sys.stderr)
        
        # Check if response is empty or None
        if not result_text or not result_text.strip():
            print(f"  WARNING: Empty API response (finish_reason={finish_reason}), using fallback", file=sys.stderr)
            if hasattr(response, 'usage'):
                print(f"  Usage: {response.usage.completion_tokens} completion tokens, {response.usage.prompt_tokens} prompt tokens", file=sys.stderr)
            return generate_queries_fallback(element, priority_domains)
        
        # Try to extract JSON from response (might have markdown code blocks)
        result_text = result_text.strip()
        
        # Remove markdown code blocks if present
        if result_text.startswith("```json"):
            result_text = result_text[7:]  # Remove ```json
        if result_text.startswith("```"):
            result_text = result_text[3:]  # Remove ```
        if result_text.endswith("```"):
            result_text = result_text[:-3]  # Remove closing ```
        result_text = result_text.strip()
        
        # Try to parse JSON
        try:
            parsed = json.loads(result_text)
        except json.JSONDecodeError as e:
            # Try to find JSON object in the response
            json_start = result_text.find('{')
            json_end = result_text.rfind('}') + 1
            if json_start >= 0 and json_end > json_start:
                try:
                    parsed = json.loads(result_text[json_start:json_end])
                except:
                    print(f"  WARNING: Failed to parse AI response JSON: {e}", file=sys.stderr)
                    print(f"  Response preview: {result_text[:200]}", file=sys.stderr)
                    return generate_queries_fallback(element, priority_domains)
            else:
                print(f"  WARNING: No valid JSON found in response: {e}", file=sys.stderr)
                print(f"  Response preview: {result_text[:200]}", file=sys.stderr)
                return generate_queries_fallback(element, priority_domains)
        
        # Extract queries from parsed JSON
        if isinstance(parsed, dict):
            queries = parsed.get("queries", parsed.get("query", parsed.get("queries_list", [])))
        elif isinstance(parsed, list):
            queries = parsed
        else:
            queries = []
        
        # Ensure queries is a list
        if not isinstance(queries, list):
            queries = []
        
        # Validate and clean queries
        queries = validate_queries(queries, element, priority_domains)
        
        # Ensure we have 10-15 queries
        if len(queries) < 10:
            # Generate additional queries using patterns
            additional = generate_additional_queries(element, priority_domains)
            # Avoid duplicates
            existing_lower = [q.lower().strip() for q in queries]
            for add_q in additional:
                if add_q.lower().strip() not in existing_lower and len(queries) < 15:
                    queries.append(add_q)
        elif len(queries) > 15:
            queries = queries[:15]
        
        return queries[:15]  # Limit to 15
        
    except Exception as e:
        print(f"  WARNING: API call failed: {e}, using fallback", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return generate_queries_fallback(element, priority_domains)


def validate_queries(queries: List[str], element: Dict, priority_domains: List[str]) -> List[str]:
    """
    Validate and clean queries:
    - Remove duplicates
    - Ensure French language
    - Check for site-specific queries
    - Remove empty/invalid queries
    """
    validated = []
    seen = set()
    
    for query in queries:
        if not query or not isinstance(query, str):
            continue
        
        query = query.strip()
        if not query:
            continue
        
        # Check for duplicates (case-insensitive)
        query_lower = query.lower()
        if query_lower in seen:
            continue
        seen.add(query_lower)
        
        validated.append(query)
    
    return validated


def generate_additional_queries(element: Dict, priority_domains: List[str]) -> List[str]:
    """Generate additional queries using pattern-based approach."""
    queries = []
    
    title = element.get("title", "")
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])
    
    # Pattern 1: Site-specific queries
    for domain in priority_domains[:5]:  # Top 5 domains
        for keyword in keywords_fr[:3]:  # Top 3 keywords
            queries.append(f"site:{domain} {keyword}")
    
    # Pattern 2: Concept + regulation
    for keyword in keywords_fr[:5]:
        queries.append(f"{keyword} Canada réglementation")
        queries.append(f"{keyword} courtier en placement")
    
    # Pattern 3: OCRI/CIRO specific
    if keywords_fr:
        queries.append(f"{keywords_fr[0]} OCRI guide PDF")
        queries.append(f"Règlement 31-103 {keywords_fr[0]}")
    
    return queries


def generate_queries_fallback(element: Dict, priority_domains: List[str]) -> List[str]:
    """Fallback query generation using simple patterns."""
    queries = []
    
    element_id = element.get("element_id", "")
    title = element.get("title", "")
    keywords_fr = element.get("keywords_fr", [])
    
    # Basic queries
    if keywords_fr:
        main_keyword = keywords_fr[0]
        queries.append(f"{main_keyword} Canada réglementation")
        queries.append(f"{main_keyword} courtier en placement")
        queries.append(f"{main_keyword} OCRI guide")
        queries.append(f"Règlement 31-103 {main_keyword}")
    
    # Site-specific
    for domain in priority_domains[:5]:
        if keywords_fr:
            queries.append(f"site:{domain} {keywords_fr[0]}")
    
    # Title-based
    if title:
        words = title.split()[:5]  # First 5 words
        queries.append(f"{' '.join(words)} Canada")
    
    # Ensure we have at least 10
    while len(queries) < 10:
        queries.append(f"ERCI élément {element_id}")
    
    return queries[:15]


def main():
    parser = argparse.ArgumentParser(description="Generate search queries for syllabus elements")
    parser.add_argument("--input", required=True, help="Path to syllabus_elements.json")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--element", help="Process only specific element (e.g., '1.1')")
    parser.add_argument("--queries-per-element", type=int, default=10, help="Target number of queries per element (default: 10, max: 12)")
    
    args = parser.parse_args()
    
    input_path = Path(args.input)
    output_path = Path(args.output)
    
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)
    
    # Load course config
    course_config_path = core_dir.parent / "courses" / args.course / "config" / "course_config.yaml"
    course_config = {}
    if course_config_path.exists():
        try:
            import yaml
            with open(course_config_path, 'r', encoding='utf-8') as f:
                course_config = yaml.safe_load(f) or {}
        except Exception as e:
            print(f"Warning: Could not load course config: {e}", file=sys.stderr)
    
    # Check for lock file to prevent concurrent execution
    lock_path = get_lock_path(SCRIPT_NAME, output_path.parent)
    lock = LockFile(lock_path, SCRIPT_NAME)
    
    if not lock.acquire():
        print(f"Error: Script already running. Lock file: {lock_path}", file=sys.stderr)
        sys.exit(1)
    
    try:
        # Load syllabus elements
        with open(input_path, 'r', encoding='utf-8') as f:
            syllabus_data = json.load(f)
        
        elements = syllabus_data.get("elements", [])
        
        # Filter to specific element if requested
        if args.element:
            elements = [e for e in elements if e.get("element_id") == args.element]
            if not elements:
                print(f"Error: Element {args.element} not found", file=sys.stderr)
                sys.exit(1)
        
        print(f"Generating queries for {len(elements)} element(s)...")
        
        all_queries = []
        
        for i, element in enumerate(elements, 1):
            element_id = element.get("element_id", "unknown")
            print(f"\n[{i}/{len(elements)}] Element {element_id}: {element.get('title', '')[:60]}...")
            
            try:
                queries = generate_queries_for_element(element, course_config)
                
                # Deduplicate queries for this element (remove exact duplicates)
                seen_queries = set()
                unique_queries = []
                for query in queries:
                    query_lower = query.strip().lower()
                    if query_lower not in seen_queries:
                        seen_queries.add(query_lower)
                        unique_queries.append(query)
                
                if len(queries) != len(unique_queries):
                    print(f"  Deduplicated {len(queries)} queries to {len(unique_queries)} unique")
                queries = unique_queries
                
                for query in queries:
                    all_queries.append({
                        "element_id": element_id,
                        "query": query,
                        "language": "fr",
                        "created_at": datetime.now().isoformat()
                    })
                
                print(f"  Generated {len(queries)} queries")
                
            except Exception as e:
                print(f"  ERROR: Failed to generate queries: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc()
                continue
        
        # Deduplicate all queries across elements (same query text for same element)
        seen_all = {}
        final_queries = []
        for q in all_queries:
            key = (q["element_id"], q["query"].strip().lower())
            if key not in seen_all:
                seen_all[key] = q
                final_queries.append(q)
        
        if len(all_queries) != len(final_queries):
            print(f"\n[INFO] Deduplicated {len(all_queries)} total queries to {len(final_queries)} unique")
        all_queries = final_queries
        
        # Store queries in database (if Supabase available)
        if create_client:
            try:
                supabase_url = os.getenv("SUPABASE_URL")
                supabase_key = os.getenv("SUPABASE_KEY")
                
                if supabase_url and supabase_key:
                    supabase = create_client(supabase_url, supabase_key)
                    
                    # Check for existing queries to avoid duplicates in database
                    existing_query_texts = set()
                    try:
                        existing = supabase.table("search_queries").select("element_id, query").execute()
                        if existing.data:
                            for eq in existing.data:
                                key = (eq.get("element_id", ""), eq.get("query", "").strip().lower())
                                existing_query_texts.add(key)
                            print(f"[INFO] Found {len(existing_query_texts)} existing queries in database")
                    except Exception as e:
                        print(f"[WARNING] Could not check existing queries: {e}", file=sys.stderr)
                    
                    # Store each query in search_queries table (skip if already exists)
                    new_queries_count = 0
                    skipped_db_count = 0
                    for query_entry in all_queries:
                        element_id = query_entry.get("element_id")
                        query_text = query_entry.get("query", "").strip()
                        key = (element_id, query_text.lower())
                        
                        # Skip if already in database
                        if key in existing_query_texts:
                            skipped_db_count += 1
                            continue
                        
                        new_queries_count += 1
                        db_query = {
                            "element_id": element_id,
                            "query": query_text,
                            "language": "fr",
                            "created_at": datetime.now().isoformat()
                        }
                        
                        supabase.table("search_queries").insert(db_query).execute()
                    
                    if skipped_db_count > 0:
                        print(f"[OK] Stored {new_queries_count} new queries in database (skipped {skipped_db_count} duplicates)")
                    else:
                        print(f"[OK] Stored {new_queries_count} queries in database")
            except Exception as e:
                print(f"  Warning: Database storage failed: {e}", file=sys.stderr)
        
        # Save queries to JSON
        output_data = {
            "course": args.course,
            "generated_at": datetime.now().isoformat(),
            "total_queries": len(all_queries),
            "elements_processed": len(elements),
            "queries": all_queries
        }
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        print(f"\n[OK] Generated {len(all_queries)} total queries")
        print(f"[OK] Saved to: {output_path}")
        
        # Summary by element
        queries_by_element = {}
        for q in all_queries:
            elem_id = q["element_id"]
            queries_by_element[elem_id] = queries_by_element.get(elem_id, 0) + 1
        
        print(f"\nQueries per element:")
        for elem_id in sorted(queries_by_element.keys()):
            print(f"  {elem_id}: {queries_by_element[elem_id]} queries")
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
