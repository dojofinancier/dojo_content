#!/usr/bin/env python3
"""
Score source reliability and select sources for ingestion.
Implements reliability scoring rubric (0-100) and automatic decisions.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime
from urllib.parse import urlparse

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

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

SCRIPT_NAME = "score_sources"

# Import Supabase client (handle if not available)
try:
    from supabase import create_client
except ImportError:
    create_client = None


# Tier A domains (Authoritative)
TIER_A_DOMAINS = {
    'ciro.ca', 'www.ciro.ca', 'ocri.ca', 'www.ocri.ca',
    'lautorite.qc.ca', 'www.lautorite.qc.ca',
    'securities-administrators.ca', 'www.securities-administrators.ca',
    'laws-lois.justice.gc.ca', 'www.laws-lois.justice.gc.ca',
    'fintrac-canafe.gc.ca', 'www.fintrac-canafe.gc.ca',
    'canada.ca', 'www.canada.ca'
}

# Tier B domains (Pedagogical Reference)
TIER_B_DOMAINS = {
    'csi.ca', 'www.csi.ca',
    'fcpi.ca', 'www.fcpi.ca',
    'osfi-bsif.gc.ca', 'www.osfi-bsif.gc.ca',
    'bankofcanada.ca', 'www.bankofcanada.ca',
    'obsi.ca', 'www.obsi.ca'
}

# Tier C domains (Supplemental)
TIER_C_DOMAINS = {
    # Universities
    'hec.ca', 'rotman.utoronto.ca', 'schulich.yorku.ca',
    # Banks (education portals)
    'td.com', 'rbc.com', 'bmo.com',
    # Other
    'cfa.ca', 'cfainstitute.org'
}


def get_domain_tier(domain: str) -> str:
    """Determine tier based on domain."""
    domain_lower = domain.lower().replace('www.', '')
    
    if domain_lower in TIER_A_DOMAINS or any(tier_a in domain_lower for tier_a in ['ciro', 'ocri', 'lautorite', 'securities-administrators', 'laws-lois', 'fintrac']):
        return 'A'
    elif domain_lower in TIER_B_DOMAINS or any(tier_b in domain_lower for tier_b in ['csi', 'fcpi', 'osfi', 'bankofcanada']):
        return 'B'
    elif domain_lower in TIER_C_DOMAINS or any(tier_c in domain_lower for tier_c in ['hec', 'rotman', 'schulich', 'td', 'rbc', 'bmo']):
        return 'C'
    else:
        # Default to C for unknown domains
        return 'C'


def score_authority(domain: str, tier: str) -> int:
    """
    Score authority (0-5, weighted 40%).
    
    5: laws/regulators/SRO
    4: recognized associations / major banks (education)
    3: academia / reputable publishers
    2: mainstream media / expert blogs
    0-1: forums / unattributed
    """
    if tier == 'A':
        return 5
    elif tier == 'B':
        return 4
    elif tier == 'C':
        # Check if it's academia
        if any(edu in domain.lower() for edu in ['edu', 'university', 'hec', 'rotman', 'schulich']):
            return 3
        else:
            return 2
    else:
        return 1


def score_traceability(candidate: Dict) -> int:
    """
    Score traceability (0-5, weighted 20%).
    
    - Clear author/org
    - Visible update date
    - References to official docs
    """
    score = 0
    
    title = candidate.get("title", "").lower()
    snippet = candidate.get("snippet", "").lower()
    url = candidate.get("url", "").lower()
    
    # Check for official organization names
    if any(org in title or org in snippet for org in ['ciro', 'ocri', 'acvm', 'csa', 'amf', 'règlement', 'loi']):
        score += 2
    
    # Check for date references
    if any(date_word in snippet for date_word in ['2024', '2025', 'janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']):
        score += 1
    
    # Check for PDF (more stable)
    if '.pdf' in url or 'pdf' in snippet:
        score += 1
    
    # Check for guidance/regulation keywords
    if any(keyword in snippet for keyword in ['guide', 'règlement', 'règle', 'loi', 'directive', 'bulletin']):
        score += 1
    
    return min(score, 5)


def score_recency(candidate: Dict, is_volatile_topic: bool = False) -> int:
    """
    Score recency (0-5, weighted 15%).
    
    Higher weight if topic is volatile (rules/deadlines/thresholds).
    """
    snippet = candidate.get("snippet", "").lower()
    url = candidate.get("url", "").lower()
    
    score = 3  # Default moderate score
    
    # Check for recent dates
    if '2025' in snippet or '2025' in url:
        score = 5
    elif '2024' in snippet or '2024' in url:
        score = 4
    elif '2023' in snippet or '2023' in url:
        score = 3
    else:
        score = 2
    
    # Boost for volatile topics if recent
    if is_volatile_topic and score >= 4:
        score = 5
    
    return score


def score_stability(candidate: Dict) -> int:
    """
    Score stability (0-5, weighted 15%).
    
    PDF > static HTML > dynamic page
    """
    url = candidate.get("url", "").lower()
    
    if '.pdf' in url:
        return 5
    elif any(static in url for static in ['/guide/', '/regulation/', '/rule/', '/loi/', '/règlement/']):
        return 4
    elif any(dynamic in url for dynamic in ['/news/', '/blog/', '/article/', '/post/']):
        return 2
    else:
        return 3


def score_consistency(candidate: Dict, other_candidates: List[Dict]) -> int:
    """
    Score consistency (0-5, weighted 10%).
    
    Cross-source agreement (simplified - would need content analysis for full implementation).
    """
    # For now, give moderate score
    # Full implementation would compare content across sources
    return 3


def calculate_reliability_score(candidate: Dict, element: Dict, all_candidates: List[Dict]) -> Dict:
    """
    Calculate reliability score (0-100) for a candidate source.
    
    Scoring rubric:
    - Authority (40%): 0-5 points
    - Traceability (20%): 0-5 points
    - Recency (15%): 0-5 points
    - Stability (15%): 0-5 points
    - Consistency (10%): 0-5 points
    """
    url = candidate.get("url", "")
    domain = urlparse(url).netloc.lower()
    tier = get_domain_tier(domain)
    
    # Check if element is about volatile topics (rules/deadlines/thresholds)
    title = element.get("title", "").lower()
    description = element.get("description", "").lower()
    is_volatile = any(keyword in title or keyword in description for keyword in [
        'règle', 'règlement', 'délai', 'seuil', 'montant', 'deadline', 'threshold'
    ])
    
    # Calculate component scores
    authority_score = score_authority(domain, tier)
    traceability_score = score_traceability(candidate)
    recency_score = score_recency(candidate, is_volatile)
    stability_score = score_stability(candidate)
    consistency_score = score_consistency(candidate, all_candidates)
    
    # Weighted average
    reliability_score = (
        authority_score * 0.40 +
        traceability_score * 0.20 +
        recency_score * 0.15 +
        stability_score * 0.15 +
        consistency_score * 0.10
    ) * 20  # Scale to 0-100
    
    # Automatic decision
    if reliability_score >= 80:
        status = "approved"
    elif reliability_score >= 60:
        status = "needs_review"
    else:
        status = "rejected"
    
    return {
        "reliability_score": round(reliability_score, 1),
        "tier": tier,
        "status": status,
        "component_scores": {
            "authority": authority_score,
            "traceability": traceability_score,
            "recency": recency_score,
            "stability": stability_score,
            "consistency": consistency_score
        }
    }


def select_sources_for_element(candidates: List[Dict], element: Dict, max_sources: int = 8) -> List[Dict]:
    """
    Select top sources for an element based on reliability scores.
    
    Prioritizes:
    1. Tier A sources (especially for regulatory elements)
    2. Higher reliability scores
    3. Diversity of sources
    """
    # Calculate scores for all candidates
    scored_candidates = []
    for candidate in candidates:
        score_data = calculate_reliability_score(candidate, element, candidates)
        scored_candidate = {
            **candidate,
            **score_data
        }
        scored_candidates.append(scored_candidate)
    
    # Check if element requires Tier A source
    title = element.get("title", "").lower()
    description = element.get("description", "").lower()
    requires_tier_a = any(keyword in title or keyword in description for keyword in [
        'règle', 'règlement', 'délai', 'seuil', 'obligation', 'loi', 'regulation'
    ])
    
    # Separate by tier and status
    approved_tier_a = [c for c in scored_candidates if c["tier"] == "A" and c["status"] == "approved"]
    approved_other = [c for c in scored_candidates if c["status"] == "approved" and c["tier"] != "A"]
    needs_review = [c for c in scored_candidates if c["status"] == "needs_review"]
    
    # Select sources
    selected = []
    
    # Priority 1: Tier A approved (required for regulatory elements)
    if requires_tier_a and approved_tier_a:
        selected.extend(sorted(approved_tier_a, key=lambda x: x["reliability_score"], reverse=True)[:2])
    
    # Priority 2: Other approved sources
    remaining_slots = max_sources - len(selected)
    if remaining_slots > 0:
        selected.extend(sorted(approved_other, key=lambda x: x["reliability_score"], reverse=True)[:remaining_slots])
    
    # Priority 3: Needs review (if we don't have enough)
    remaining_slots = max_sources - len(selected)
    if remaining_slots > 0 and needs_review:
        selected.extend(sorted(needs_review, key=lambda x: x["reliability_score"], reverse=True)[:remaining_slots])
    
    return selected[:max_sources]


def main():
    parser = argparse.ArgumentParser(description="Score source reliability and select sources")
    parser.add_argument("--candidates", required=True, help="Path to source_candidates.json")
    parser.add_argument("--syllabus", required=True, help="Path to syllabus_elements.json")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--element", help="Process only specific element (e.g., '1.1')")
    parser.add_argument("--max-sources-per-element", type=int, default=8, help="Max sources to select per element")
    
    args = parser.parse_args()
    
    candidates_path = Path(args.candidates)
    syllabus_path = Path(args.syllabus)
    output_path = Path(args.output)
    
    if not candidates_path.exists():
        print(f"Error: Candidates file not found: {candidates_path}", file=sys.stderr)
        sys.exit(1)
    
    if not syllabus_path.exists():
        print(f"Error: Syllabus file not found: {syllabus_path}", file=sys.stderr)
        sys.exit(1)
    
    # Check for lock file to prevent concurrent execution
    lock_path = get_lock_path(SCRIPT_NAME, output_path.parent)
    lock = LockFile(lock_path, SCRIPT_NAME)
    
    if not lock.acquire():
        print(f"Error: Script already running. Lock file: {lock_path}", file=sys.stderr)
        sys.exit(1)
    
    try:
        # Load data
        with open(candidates_path, 'r', encoding='utf-8') as f:
            candidates_data = json.load(f)
        
        with open(syllabus_path, 'r', encoding='utf-8') as f:
            syllabus_data = json.load(f)
        
        candidates = candidates_data.get("candidates", [])
        elements = syllabus_data.get("elements", [])
        
        # Filter to specific element if requested
        if args.element:
            elements = [e for e in elements if e.get("element_id") == args.element]
            candidates = [c for c in candidates if c.get("element_id") == args.element]
            if not elements:
                print(f"Error: Element {args.element} not found", file=sys.stderr)
                sys.exit(1)
        
        print(f"Scoring sources for {len(elements)} element(s)...")
    
        all_scored_sources = []
        all_candidates_scored = []
        
        # Group candidates by element
        candidates_by_element = {}
        for candidate in candidates:
            element_id = candidate.get("element_id")
            if element_id not in candidates_by_element:
                candidates_by_element[element_id] = []
            candidates_by_element[element_id].append(candidate)
        
        for element in elements:
            element_id = element.get("element_id", "unknown")
            element_candidates = candidates_by_element.get(element_id, [])
            
            if not element_candidates:
                print(f"\nElement {element_id}: No candidates found")
                continue
            
            print(f"\nElement {element_id}: {len(element_candidates)} candidates")
            
            # Score all candidates
            for candidate in element_candidates:
                score_data = calculate_reliability_score(candidate, element, element_candidates)
                scored_candidate = {
                    **candidate,
                    **score_data,
                    "scored_at": datetime.now().isoformat()
                }
                all_candidates_scored.append(scored_candidate)
            
            # Select sources for this element
            selected = select_sources_for_element(element_candidates, element, args.max_sources_per_element)
            
            print(f"  Selected {len(selected)} sources:")
            for i, source in enumerate(selected, 1):
                print(f"    {i}. [{source['tier']}] {source['url'][:60]}... (score: {source['reliability_score']:.1f}, {source['status']})")
            
            # Add to selected sources
            for source in selected:
                all_scored_sources.append({
                    **source,
                    "element_id": element_id,
                    "selected_at": datetime.now().isoformat()
                })
        
        # Save results
        output_data = {
            "course": args.course,
            "scored_at": datetime.now().isoformat(),
            "total_candidates_scored": len(all_candidates_scored),
            "total_sources_selected": len(all_scored_sources),
            "elements_processed": len(elements),
            "candidates_scored": all_candidates_scored,
            "sources_selected": all_scored_sources
        }
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        print(f"\n[OK] Scored {len(all_candidates_scored)} candidates")
        print(f"[OK] Selected {len(all_scored_sources)} sources for ingestion")
        print(f"[OK] Saved to: {output_path}")
        
        # Summary by status
        status_counts = {}
        tier_counts = {}
        for source in all_scored_sources:
            status = source.get("status", "unknown")
            tier = source.get("tier", "unknown")
            status_counts[status] = status_counts.get(status, 0) + 1
            tier_counts[tier] = tier_counts.get(tier, 0) + 1
        
        print(f"\nStatus distribution:")
        for status, count in sorted(status_counts.items()):
            print(f"  {status}: {count}")
        
        print(f"\nTier distribution:")
        for tier, count in sorted(tier_counts.items()):
            print(f"  Tier {tier}: {count}")
        
        # Store scored candidates and selected sources in database (if Supabase available)
        if create_client:
            try:
                supabase_url = os.getenv("SUPABASE_URL")
                supabase_key = os.getenv("SUPABASE_KEY")
                
                if supabase_url and supabase_key:
                    supabase = create_client(supabase_url, supabase_key)
                    
                    # Store scored candidates in source_candidates table
                    for candidate in all_candidates_scored:
                        db_candidate = {
                            "element_id": candidate.get("element_id"),
                            "url": candidate.get("url"),
                            "title": candidate.get("title", ""),
                            "snippet": candidate.get("snippet", ""),
                            "reliability_score": candidate.get("reliability_score", 0),
                            "tier": candidate.get("tier", "C"),
                            "status": candidate.get("status", "rejected"),
                            "component_scores": json.dumps(candidate.get("component_scores", {})),
                            "scored_at": candidate.get("scored_at", datetime.now().isoformat())
                        }
                        
                        # Upsert (update if exists, insert if not)
                        supabase.table("source_candidates").upsert(
                            db_candidate,
                            on_conflict="url,element_id"
                        ).execute()
                    
                    print(f"\n[OK] Stored {len(all_candidates_scored)} scored candidates in database")
            except Exception as e:
                print(f"  Warning: Database storage failed: {e}", file=sys.stderr)
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
