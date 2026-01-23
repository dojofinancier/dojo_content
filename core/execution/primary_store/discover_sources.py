#!/usr/bin/env python3
"""
Discover source URLs using Perplexity Search API.
Executes search queries and collects candidate URLs for each element.

OPTIMIZATIONS IMPLEMENTED:
- Query caching: Loads existing candidates and skips already-processed queries
- Database tracking: Checks source_candidates table for processed queries
- Query deduplication: Removes duplicate queries before processing
- Smart skipping: Only queries Perplexity for new queries

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime
from urllib.parse import urlparse, urlunparse, parse_qs

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

try:
    import requests
except ImportError:
    print("Error: requests not installed. Install with: pip install requests", file=sys.stderr)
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
    from .utils import LockFile, get_lock_path, ensure_utf8_output
except ImportError:
    # Fallback for direct script execution
    utils_path = Path(__file__).parent
    sys.path.insert(0, str(utils_path))
    from utils import LockFile, get_lock_path, ensure_utf8_output

SCRIPT_NAME = "discover_sources"

# Import cost tracker (handle if not available)
try:
    from core.execution.primary_store.track_costs import CostTracker
except ImportError:
    CostTracker = None


def canonicalize_url(url: str) -> str:
    """
    Canonicalize URL by removing tracking parameters and normalizing.
    
    - Remove common tracking params (utm_*, ref, source, etc.)
    - Normalize trailing slashes
    - Convert to lowercase for domain
    """
    try:
        parsed = urlparse(url)
        
        # Remove tracking parameters
        query_params = parse_qs(parsed.query, keep_blank_values=True)
        filtered_params = {
            k: v for k, v in query_params.items()
            if not k.startswith(('utm_', 'ref', 'source', 'fbclid', 'gclid'))
        }
        
        # Reconstruct URL
        new_query = '&'.join(f"{k}={v[0]}" for k, v in filtered_params.items() if v)
        canonical = urlunparse((
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip('/') or '/',
            parsed.params,
            new_query,
            ''  # Remove fragment
        ))
        
        return canonical
    except Exception:
        return url  # Return original if parsing fails


def search_perplexity(query: str, api_key: str, max_results: int = 10) -> List[Dict]:
    """
    Search Perplexity Search API for URLs.
    
    Uses the Search API endpoint (not chat completions) which returns raw search results.
    Pricing: $5.00 per 1K requests (no token costs)
    
    Returns list of candidate URLs with metadata.
    """
    url = "https://api.perplexity.ai/search"
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    # Search API parameters
    # max_results: 1-20 (default 10)
    # country: ISO 3166-1 alpha-2 code (e.g., "CA" for Canada)
    # search_domain_filter: Allowlist/denylist domains (max 20 entries)
    # search_language_filter: Filter by language (ISO 639-1 codes)
    
    # Extract domain from query if it contains "site:" syntax
    # Perplexity Search API uses search_domain_filter, not "site:" syntax
    domain_filter = []
    query_clean = query
    
    # Check if query uses "site:" syntax (e.g., "site:ciro.ca topic")
    import re
    site_pattern = r'site:([^\s]+)'
    site_matches = re.findall(site_pattern, query, re.IGNORECASE)
    
    if site_matches:
        # Extract domains from "site:" syntax
        for domain in site_matches:
            domain = domain.strip().replace('www.', '')
            if domain:
                domain_filter.append(domain)
        # Remove "site:domain" from query
        query_clean = re.sub(r'site:[^\s]+\s*', '', query, flags=re.IGNORECASE).strip()
    
    # Also check if query mentions tier A domains (for domain-specific targeting)
    tier_a_domains = ['ciro.ca', 'ocri.ca', 'lautorite.qc.ca', 'securities-administrators.ca', 
                      'laws-lois.justice.gc.ca', 'fintrac-canafe.gc.ca']
    
    # If query explicitly mentions a domain, add it to filter
    for domain in tier_a_domains:
        domain_variants = [domain, domain.replace('.', ' '), domain.replace('-', ' ')]
        if any(variant in query.lower() for variant in domain_variants):
            if domain not in domain_filter:
                domain_filter.append(domain)
    
    payload = {
        "query": query_clean,
        "max_results": min(max_results, 20),  # API limit is 20
        "country": "CA",  # Focus on Canadian sources
        "search_language_filter": ["fr"]  # Prefer French content
    }
    
    # Add domain filter if we have specific domains to target (max 20)
    if domain_filter:
        payload["search_domain_filter"] = domain_filter[:20]
    
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=30)
        
        # Better error handling
        if response.status_code != 200:
            error_detail = response.text
            try:
                error_json = response.json()
                error_detail = error_json.get("error", {}).get("message", error_detail)
            except:
                pass
            print(f"  DEBUG: Perplexity Search API error {response.status_code}: {error_detail[:200]}", file=sys.stderr)
            return []
        
        response.raise_for_status()
        
        data = response.json()
        
        # Search API returns results in a "results" array
        results = data.get("results", [])
        
        candidates = []
        for idx, result in enumerate(results):
            candidates.append({
                "url": canonicalize_url(result.get("url", "")),
                "title": result.get("title", "")[:200],
                "snippet": result.get("snippet", "")[:300],
                "rank": idx + 1,
                "date": result.get("date", ""),
                "last_updated": result.get("last_updated", "")
            })
        
        return candidates[:max_results]
        
    except requests.exceptions.RequestException as e:
        print(f"  ERROR: Perplexity Search API request failed: {e}", file=sys.stderr)
        return []
    except Exception as e:
        print(f"  ERROR: Failed to parse Perplexity Search API response: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return []


def pre_filter_candidates(candidates: List[Dict]) -> List[Dict]:
    """
    Pre-filter candidates to remove unwanted domains.
    
    Auto-reject:
    - Forums: reddit.com, quora.com, forums.*
    - User-generated: wikipedia.org (use for leads only)
    - Login walls, error pages
    - Non-Canadian jurisdictions (unless explicitly relevant)
    """
    rejected_domains = {
        'reddit.com', 'www.reddit.com',
        'quora.com', 'www.quora.com',
        'stackoverflow.com', 'stackexchange.com',
        'wikipedia.org', 'en.wikipedia.org', 'fr.wikipedia.org',
    }
    
    filtered = []
    for candidate in candidates:
        url = candidate.get("url", "")
        try:
            domain = urlparse(url).netloc.lower()
            
            # Check for rejected domains
            if any(rejected in domain for rejected in rejected_domains):
                continue
            
            # Check for forum patterns
            if 'forum' in domain or 'discussion' in domain:
                continue
            
            # Prefer Canadian domains (.ca) or known good domains
            if '.ca' in domain or any(good in domain for good in ['ciro.ca', 'ocri.ca', 'lautorite.qc.ca', 'csi.ca']):
                candidate["priority"] = "high"
            else:
                candidate["priority"] = "normal"
            
            filtered.append(candidate)
            
        except Exception:
            # If URL parsing fails, skip it
            continue
    
    return filtered


def main():
    ensure_utf8_output()
    parser = argparse.ArgumentParser(description="Discover source URLs using Perplexity Search API")
    parser.add_argument("--queries", required=True, help="Path to search_queries.json")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--element", help="Process only specific element (e.g., '1.1')")
    parser.add_argument("--max-results-per-query", type=int, default=10, help="Max results per query")
    parser.add_argument("--delay", type=float, default=1.0, help="Delay between API calls (seconds)")
    parser.add_argument("--cost-log", help="Path to cost log file for tracking")
    
    args = parser.parse_args()
    
    queries_path = Path(args.queries)
    output_path = Path(args.output)
    
    if not queries_path.exists():
        print(f"Error: Queries file not found: {queries_path}", file=sys.stderr)
        sys.exit(1)
    
    # Load queries
    with open(queries_path, 'r', encoding='utf-8') as f:
        queries_data = json.load(f)
    
    # Handle both formats: "queries" (from generate_queries.py) or "all_queries" (from export_queries.py)
    queries = queries_data.get("queries", queries_data.get("all_queries", []))
    
    # Filter to specific element if requested
    if args.element:
        queries = [q for q in queries if q.get("element_id") == args.element]
        if not queries:
            print(f"Error: No queries found for element {args.element}", file=sys.stderr)
            sys.exit(1)
    
    # SOLUTION 2: Deduplicate queries before processing
    # Remove duplicate queries (same element_id + query text)
    seen_queries = {}
    unique_queries = []
    for q in queries:
        element_id = q.get("element_id", "")
        query_text = q.get("query", "").strip()
        key = (element_id, query_text.lower())
        if key not in seen_queries:
            seen_queries[key] = q
            unique_queries.append(q)
    
    if len(queries) != len(unique_queries):
        print(f"[INFO] Deduplicated {len(queries)} queries to {len(unique_queries)} unique queries")
    queries = unique_queries
    
    # Load cost tracker
    cost_tracker = None
    if args.cost_log and CostTracker:
        cost_log_path = Path(args.cost_log)
        cost_tracker = CostTracker.load(cost_log_path)
    
    # SOLUTION 3: Load existing source_candidates to skip already-processed queries
    existing_candidates = []
    processed_queries = set()  # Track (element_id, query_text) pairs already processed
    
    if output_path.exists():
        try:
            with open(output_path, 'r', encoding='utf-8') as f:
                existing_data = json.load(f)
                existing_candidates = existing_data.get("candidates", [])
                # Build set of already-processed queries
                for candidate in existing_candidates:
                    elem_id = candidate.get("element_id", "")
                    query_text = candidate.get("query", "").strip()
                    if elem_id and query_text:
                        processed_queries.add((elem_id, query_text.lower()))
                print(f"[INFO] Loaded {len(existing_candidates)} existing candidates")
                print(f"[INFO] Found {len(processed_queries)} already-processed queries")
        except Exception as e:
            print(f"[WARNING] Could not load existing candidates: {e}", file=sys.stderr)
    
    # SOLUTION 4: Check database for processed queries (if Supabase available)
    try:
        from supabase import create_client, Client
        supabase_url = os.getenv("SUPABASE_URL")
        supabase_key = os.getenv("SUPABASE_KEY")
        if supabase_url and supabase_key:
            supabase = create_client(supabase_url, supabase_key)
            # Check source_candidates table for already-processed queries
            try:
                db_candidates = supabase.table("source_candidates").select("element_id, query").execute()
                if db_candidates.data:
                    for candidate in db_candidates.data:
                        elem_id = candidate.get("element_id", "")
                        query_text = (candidate.get("query") or "").strip()
                        if elem_id and query_text:
                            processed_queries.add((elem_id, query_text.lower()))
                    print(f"[INFO] Found {len(processed_queries)} processed queries in database")
            except Exception as e:
                print(f"[WARNING] Could not check database: {e}", file=sys.stderr)
    except ImportError:
        pass  # Supabase not available

    # Load zero-result query cache (proactive skip)
    zero_cache_path = output_path.parent / "perplexity_zero_queries.json"
    zero_result_queries = set()
    if zero_cache_path.exists():
        try:
            with open(zero_cache_path, "r", encoding="utf-8") as f:
                cache_data = json.load(f)
            for cached in cache_data.get("queries", []):
                if isinstance(cached, str):
                    zero_result_queries.add(cached.strip().lower())
        except Exception:
            zero_result_queries = set()
    
    # Filter out already-processed queries
    queries_to_process = []
    skipped_count = 0
    for q in queries:
        element_id = q.get("element_id", "")
        query_text = q.get("query", "").strip()
        key = (element_id, query_text.lower())
        if key not in processed_queries and query_text.lower() not in zero_result_queries:
            queries_to_process.append(q)
        else:
            skipped_count += 1
    
    if skipped_count > 0:
        print(f"[INFO] Skipping {skipped_count} already-processed queries")
        print(f"[INFO] Processing {len(queries_to_process)} new queries")
    queries = queries_to_process
    
    if not queries:
        print("[INFO] All queries have already been processed. Exiting.")
        sys.exit(0)
    
    # Check for lock file to prevent concurrent execution
    lock_path = get_lock_path(SCRIPT_NAME, output_path.parent)
    lock = LockFile(lock_path, SCRIPT_NAME)
    
    if not lock.acquire():
        print(f"Error: Script already running. Lock file: {lock_path}", file=sys.stderr)
        sys.exit(1)
    
    try:
        # Get Perplexity API key
        perplexity_key = os.getenv("PERPLEXITY_API_KEY")
        if not perplexity_key:
            print("Error: PERPLEXITY_API_KEY not set in environment", file=sys.stderr)
            sys.exit(1)
        
        # Initialize element cost tracker once at the beginning
        elem_cost_tracker = None
        try:
            try:
                from core.execution.primary_store.element_cost_tracker import get_tracker
            except ImportError:
                element_tracker_path = Path(__file__).parent / "element_cost_tracker.py"
                import importlib.util
                spec = importlib.util.spec_from_file_location("element_cost_tracker", element_tracker_path)
                element_tracker_module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(element_tracker_module)
                get_tracker = element_tracker_module.get_tracker
            
            notes_dir = Path(f"courses/{args.course}/output/notes")
            elem_cost_tracker = get_tracker(course=args.course, notes_dir=notes_dir)
        except Exception as e:
            print(f"  WARNING: Could not initialize element cost tracker: {e}", file=sys.stderr)
        
        print(f"\nDiscovering sources for {len(queries)} queries...")
        print(f"Max results per query: {args.max_results_per_query}")
        print(f"Delay between calls: {args.delay}s\n")

        effective_max_results = args.max_results_per_query
        if any((q.get("query", "").strip().lower().startswith("http") for q in queries)):
            effective_max_results = min(args.max_results_per_query, 5)
        
        # SOLUTION 5: Batch queries by domain for efficiency
        # Group queries by domain to potentially batch them
        queries_by_domain = {}
        for q in queries:
            query_text = q.get("query", "")
            # Extract domain from query if present
            import re
            site_match = re.search(r'site:([^\s]+)', query_text, re.IGNORECASE)
            domain = site_match.group(1) if site_match else "general"
            if domain not in queries_by_domain:
                queries_by_domain[domain] = []
            queries_by_domain[domain].append(q)
        
        all_candidates = list(existing_candidates)  # Start with existing candidates
        queries_by_element = {}
        
        for i, query_entry in enumerate(queries, 1):
            element_id = query_entry.get("element_id", "unknown")
            query = query_entry.get("query", "")
            
            if element_id not in queries_by_element:
                queries_by_element[element_id] = 0
            queries_by_element[element_id] += 1

            if query.strip().lower().startswith("http"):
                all_candidates.append({
                    "element_id": element_id,
                    "query_id": query_entry.get("query_id"),
                    "query": query,
                    "url": query.strip(),
                    "title": "Seeded URL",
                    "snippet": "Seeded URL (direct statute/source)",
                    "rank": 1,
                    "priority": "high",
                    "found_at": datetime.now().isoformat(),
                    "provider": "seed"
                })
                print(f"[{i}/{len(queries)}] Element {element_id}: Seeded URL")
                continue
            
            # Handle Unicode in query text for Windows console
            query_display = query[:60].encode('ascii', 'ignore').decode('ascii') if query else ""
            print(f"[{i}/{len(queries)}] Element {element_id}: {query_display}...")
            
            try:
                # Search Perplexity
                candidates = search_perplexity(query, perplexity_key, effective_max_results)
                
                # Pre-filter
                filtered = pre_filter_candidates(candidates)
                
                # Track cost (both old tracker and new element tracker)
                if cost_tracker:
                    cost_tracker.add_perplexity_query(1)
                
                # Track in element cost tracker (already initialized)
                if elem_cost_tracker:
                    try:
                        elem_cost_tracker.add_perplexity_query(element_id=element_id, count=1)
                    except Exception as e:
                        print(f"  WARNING: Failed to track Perplexity query: {e}", file=sys.stderr)
                
                # Store candidates
                for candidate in filtered:
                    all_candidates.append({
                        "element_id": element_id,
                        "query_id": query_entry.get("query_id"),  # If exists
                        "query": query,
                        "url": candidate["url"],
                        "title": candidate.get("title", ""),
                        "snippet": candidate.get("snippet", ""),
                        "rank": candidate.get("rank", 0),
                        "priority": candidate.get("priority", "normal"),
                        "found_at": datetime.now().isoformat(),
                        "provider": "perplexity"
                    })
                
                print(f"  Found {len(filtered)} candidates (from {len(candidates)} results)")

                if len(candidates) == 0:
                    zero_result_queries.add(query.strip().lower())
                
                # Rate limiting
                if i < len(queries):
                    time.sleep(args.delay)
                
            except Exception as e:
                print(f"  ERROR: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc()
                continue
        
        # Deduplicate by canonical URL across all queries (including existing)
        seen_urls = {}
        unique_candidates = []
        for candidate in all_candidates:
            url = candidate.get("url", "")
            if not url:
                continue
            if url not in seen_urls:
                seen_urls[url] = candidate
                unique_candidates.append(candidate)
            else:
                # Update existing entry to include this element_id if not already present
                existing = seen_urls[url]
                existing_elements = existing.get("element_ids", [])
                if not existing_elements and existing.get("element_id"):
                    existing_elements = [existing["element_id"]]
                new_element_id = candidate.get("element_id")
                if new_element_id and new_element_id not in existing_elements:
                    existing["element_ids"] = existing_elements + [new_element_id]
        
        # Save results
        output_data = {
            "course": args.course,
            "discovered_at": datetime.now().isoformat(),
            "total_candidates": len(unique_candidates),
            "total_queries": len(queries),
            "elements_processed": len(queries_by_element),
            "candidates": unique_candidates
        }
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        # Store new candidates in database (if Supabase available)
        # Identify new candidates (those not in existing_candidates)
        existing_urls = {c.get("url") for c in existing_candidates}
        new_candidates_list = [c for c in unique_candidates if c.get("url") not in existing_urls]
        new_candidates_count = len(new_candidates_list)
        
        if new_candidates_count > 0:
            try:
                from supabase import create_client
                supabase_url = os.getenv("SUPABASE_URL")
                supabase_key = os.getenv("SUPABASE_KEY")
                if supabase_url and supabase_key:
                    supabase = create_client(supabase_url, supabase_key)
                    # Store only new candidates
                    for candidate in new_candidates_list:
                            try:
                                db_entry = {
                                    "element_id": candidate.get("element_id"),
                                    "query": candidate.get("query", ""),
                                    "url": candidate.get("url"),
                                    "title": candidate.get("title", "")[:500],
                                    "snippet": candidate.get("snippet", "")[:1000],
                                    "rank": candidate.get("rank", 0),
                                    "priority": candidate.get("priority", "normal"),
                                    "found_at": candidate.get("found_at", datetime.now().isoformat()),
                                    "provider": candidate.get("provider", "perplexity")
                                }
                                # Use upsert to avoid duplicates (url + element_id as key)
                                supabase.table("source_candidates").upsert(
                                    db_entry,
                                    on_conflict="url,element_id"
                                ).execute()
                            except Exception as e:
                                error_text = str(e)
                                if "42P10" in error_text:
                                    try:
                                        supabase.table("source_candidates").insert(db_entry).execute()
                                    except Exception as insert_error:
                                        print(f"  [WARNING] Could not store candidate in database: {insert_error}", file=sys.stderr)
                                else:
                                    print(f"  [WARNING] Could not store candidate in database: {e}", file=sys.stderr)
                    print(f"[OK] Stored {new_candidates_count} new candidates in database")
            except ImportError:
                pass  # Supabase not available
            except Exception as e:
                print(f"[WARNING] Database storage failed: {e}", file=sys.stderr)
        
        # Persist zero-result query cache
        try:
            zero_cache_path.parent.mkdir(parents=True, exist_ok=True)
            with open(zero_cache_path, "w", encoding="utf-8") as f:
                json.dump({"queries": sorted(zero_result_queries)}, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

        # Save cost tracker
        if cost_tracker and args.cost_log:
            cost_tracker.save(Path(args.cost_log))
        
        print(f"\n[OK] Total unique candidate URLs: {len(unique_candidates)}")
        print(f"[OK] New candidates discovered: {new_candidates_count}")
        print(f"[OK] Processed {len(queries)} queries across {len(queries_by_element)} elements")
        print(f"[OK] Saved to: {output_path}")
        
        if cost_tracker:
            print(f"\nCost: {cost_tracker.perplexity_queries} queries = ${cost_tracker.perplexity_cost:.4f}")
            
            # Save element cost tracker (already initialized)
            if elem_cost_tracker:
                try:
                    elem_cost_tracker.save()
                    totals = elem_cost_tracker.get_totals()
                    print(f"Element cost tracking updated. Total: ${totals['total_cost']:.4f}")
                    print(f"  Perplexity queries: {totals.get('perplexity_queries', 0)} = ${totals.get('perplexity_cost', 0):.4f}")
                except Exception as e:
                    print(f"  WARNING: Failed to save element cost tracker: {e}", file=sys.stderr)
            if skipped_count > 0:
                print(f"Savings: Skipped {skipped_count} already-processed queries (saved ~${skipped_count * 0.005:.2f})")
    
    finally:
        # Ensure element cost tracker is saved even if there's an error
        if elem_cost_tracker:
            try:
                elem_cost_tracker.save()
            except Exception:
                pass  # Non-critical
        lock.release()


if __name__ == "__main__":
    main()
