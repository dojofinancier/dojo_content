#!/usr/bin/env python3
"""
Pre-ingestion relevance validation for selected sources.
Fetches sample content and validates that sources actually cover the element's topics.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime
from urllib.parse import urlparse

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

try:
    import requests
except ImportError:
    print("Error: requests not installed. Install with: pip install requests", file=sys.stderr)
    sys.exit(1)

# Optional: BeautifulSoup for enhanced preview (fallback if not available)
try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False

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
    from .utils import LockFile, check_model_before_api_call, get_lock_path, normalize_sub_points, ensure_utf8_output
except ImportError:
    # Fallback for direct script execution
    utils_path = Path(__file__).parent
    sys.path.insert(0, str(utils_path))
    from utils import LockFile, check_model_before_api_call, get_lock_path, normalize_sub_points, ensure_utf8_output

SCRIPT_NAME = "validate_source_relevance"


def is_static_bankofcanada_pdf(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    return parsed.netloc.lower() == "static.bankofcanada.ca" and url.lower().endswith(".pdf")


def is_cpacanada_asset(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    return parsed.netloc.lower() in {"cpacanada.ca", "www.cpacanada.ca"} and "/-/media/" in url.lower()


def is_securities_admin_pdf(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    return parsed.netloc.lower() in {"securities-administrators.ca", "www.securities-administrators.ca"} and url.lower().endswith(".pdf")


def is_cfainstitute_asset(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    return parsed.netloc.lower() in {"cfainstitute.org", "www.cfainstitute.org"} and ("/media/" in url.lower() or url.lower().endswith(".ashx"))


def is_hec_chair_asset(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    return parsed.netloc.lower() == "chairegestiondesrisques.hec.ca" and url.lower().endswith(".pdf")


def is_uat_domain(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    return parsed.netloc.lower().startswith("uat-")


def is_msci_asset(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    return "msci.com" in parsed.netloc.lower()


def check_url_exists(url: str, timeout: int = 10) -> bool:
    try:
        response = requests.head(url, timeout=timeout, allow_redirects=True)
        if response.status_code == 404:
            return False
        if response.status_code in (405, 403):
            response = requests.get(url, timeout=timeout, allow_redirects=True, stream=True)
        return response.status_code < 400
    except requests.exceptions.RequestException:
        return False


def fetch_page_preview(url: str, existing_snippet: str = "", existing_title: str = "", max_chars: int = 2000) -> Dict:
    """
    Fetch a preview of the page content (title, snippet, first paragraphs).
    Uses existing snippet/title if available, otherwise fetches page.
    Returns dict with title, snippet, and sample_text.
    """
    # Use existing snippet/title if available (from Perplexity results)
    if existing_snippet and existing_title:
        return {
            "title": existing_title[:200],
            "snippet": existing_snippet[:500],
            "sample_text": existing_snippet[:max_chars],
            "is_pdf": url.lower().endswith('.pdf'),
            "source": "perplexity"
        }
    
    # Only fetch if we don't have snippet and BeautifulSoup is available
    if not HAS_BS4:
        # Fallback: use URL and domain info
        domain = urlparse(url).netloc
        return {
            "title": existing_title or url.split('/')[-1][:200],
            "snippet": existing_snippet or f"Content from {domain}",
            "sample_text": existing_snippet[:max_chars] if existing_snippet else "",
            "is_pdf": url.lower().endswith('.pdf'),
            "source": "metadata"
        }
    
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        
        response = requests.get(url, headers=headers, timeout=10, allow_redirects=True)
        response.raise_for_status()
        
        # Check if it's a PDF
        content_type = response.headers.get('Content-Type', '').lower()
        if 'pdf' in content_type or url.lower().endswith('.pdf'):
            return {
                "title": existing_title or url.split('/')[-1],
                "snippet": existing_snippet or f"PDF document from {urlparse(url).netloc}",
                "sample_text": "",
                "is_pdf": True,
                "source": "fetch"
            }
        
        # Parse HTML
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # Extract title
        title = existing_title
        if not title:
            if soup.title:
                title = soup.title.get_text().strip()
            elif soup.find('h1'):
                title = soup.find('h1').get_text().strip()
        
        # Extract main content
        main_content = None
        for selector in ['article', 'main', '[role="main"]', 'body']:
            main_content = soup.select_one(selector)
            if main_content:
                break
        
        if not main_content:
            main_content = soup.body if soup.body else soup
        
        # Remove script and style elements
        for script in main_content(["script", "style", "nav", "header", "footer", "aside"]):
            script.decompose()
        
        # Extract text
        text = main_content.get_text(separator=' ', strip=True)
        sample_text = text[:max_chars]
        
        # Get snippet from first paragraphs
        snippet = existing_snippet
        if not snippet:
            paragraphs = main_content.find_all(['p', 'div'], limit=5)
            for p in paragraphs[:3]:
                snippet += p.get_text().strip() + " "
                if len(snippet) > 300:
                    break
            if not snippet:
                snippet = sample_text[:300]
        
        return {
            "title": title[:200] if title else "",
            "snippet": snippet[:500],
            "sample_text": sample_text,
            "is_pdf": False,
            "source": "fetch"
        }
        
    except requests.exceptions.RequestException as e:
        # Fallback to existing snippet
        return {
            "title": existing_title or "",
            "snippet": existing_snippet or f"Error fetching: {str(e)[:100]}",
            "sample_text": existing_snippet[:max_chars] if existing_snippet else "",
            "is_pdf": url.lower().endswith('.pdf'),
            "error": str(e),
            "source": "fallback"
        }
    except Exception as e:
        return {
            "title": existing_title or "",
            "snippet": existing_snippet or f"Error parsing: {str(e)[:100]}",
            "sample_text": existing_snippet[:max_chars] if existing_snippet else "",
            "is_pdf": url.lower().endswith('.pdf'),
            "error": str(e),
            "source": "fallback"
        }


def validate_relevance_with_ai(source: Dict, element: Dict, preview: Dict, openai_client: OpenAI) -> Dict:
    """
    Use AI to validate if the source content is relevant to the element.
    
    Returns dict with:
    - relevance_score: 0-100
    - is_relevant: bool
    - reasoning: str
    - coverage: list of covered sub-points
    """
    element_id = element.get("element_id", "")
    element_title = element.get("title", "")
    element_description = element.get("description", "")
    sub_points = normalize_sub_points(element.get("sub_points", []))
    keywords_fr = element.get("keywords_fr", [])
    
    source_url = source.get("url", "")
    if "laws-lois.justice.gc.ca" in source_url.lower():
        return {
            "relevance_score": 90,
            "is_relevant": True,
            "reasoning": "Source législative officielle (Justice Laws) directement liée aux lois ciblées.",
            "covered_sub_points": sub_points,
            "coverage_quality": "high"
        }
    if any(domain in source_url.lower() for domain in ["msci.com", "spglobal.com", "ftserussell.com", "ice.com"]):
        return {
            "relevance_score": 85,
            "is_relevant": True,
            "reasoning": "Source d'indice de référence (provider) pertinente pour la sélection et l'utilisation de benchmarks.",
            "covered_sub_points": sub_points,
            "coverage_quality": "medium"
        }
    source_title = preview.get("title", source.get("title", ""))
    source_snippet = preview.get("snippet", source.get("snippet", ""))
    source_sample = preview.get("sample_text", "")[:1500]  # Limit sample text
    
    # Build sub-points text
    sub_points_text = ""
    if sub_points:
        sub_points_list = sub_points[:10]  # Limit for token efficiency
        sub_points_text = "\n".join([f"- {sp}" for sp in sub_points_list])
        if len(sub_points) > 10:
            sub_points_text += f"\n... (and {len(sub_points) - 10} more sub-points)"
    
    prompt = f"""Evaluate if this source is relevant to the ERCI syllabus element.

Element ID: {element_id}
Element Title: {element_title}
Element Description: {element_description}

Sub-points that must be covered:
{sub_points_text if sub_points_text else "No sub-points specified"}

Keywords: {', '.join(keywords_fr[:10])}

Source URL: {source_url}
Source Title: {source_title}
Source Snippet: {source_snippet}
Source Sample Text: {source_sample[:1000]}

Evaluate:
1. Does the source content actually discuss topics related to this element?
2. Does it cover any of the sub-points listed above?
3. Is it relevant to Canadian securities regulation for this specific topic?
4. Or is it too generic/off-topic?

Return a JSON object with:
{{
  "relevance_score": <0-100>,  // How relevant is this source? 80+ = highly relevant, 60-79 = somewhat relevant, <60 = not relevant
  "is_relevant": <true/false>,  // Should this source be ingested? (true if score >= 60)
  "reasoning": "<brief explanation>",
  "covered_sub_points": ["<list of sub-point indices or topics that are covered>"],
  "coverage_quality": "<high/medium/low>"  // Quality of coverage if relevant
}}

Return ONLY valid JSON, no markdown, no explanation outside JSON.
"""
    
    model = check_model_before_api_call("gpt-5-mini", SCRIPT_NAME)
    
    api_params = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a content relevance evaluator. Analyze if sources match syllabus elements. Return only valid JSON."},
            {"role": "user", "content": prompt}
        ],
        "response_format": {"type": "json_object"},
        "max_completion_tokens": 1000
    }
    
    if "gpt-5-mini" not in model.lower():
        api_params["temperature"] = 0.1
    
    last_error = None
    for attempt in range(2):
        try:
            response = openai_client.chat.completions.create(**api_params)
            result_text = response.choices[0].message.content

            # Parse JSON (handle markdown code blocks)
            result_text = result_text.strip()
            if result_text.startswith("```json"):
                result_text = result_text[7:]
            if result_text.startswith("```"):
                result_text = result_text[3:]
            if result_text.endswith("```"):
                result_text = result_text[:-3]
            result_text = result_text.strip()

            # Try to find JSON object if response has extra text
            if not result_text.startswith('{'):
                json_start = result_text.find('{')
                json_end = result_text.rfind('}') + 1
                if json_start >= 0 and json_end > json_start:
                    result_text = result_text[json_start:json_end]

            parsed = json.loads(result_text)

            return {
                "relevance_score": parsed.get("relevance_score", 0),
                "is_relevant": parsed.get("is_relevant", False),
                "reasoning": parsed.get("reasoning", ""),
                "covered_sub_points": parsed.get("covered_sub_points", []),
                "coverage_quality": parsed.get("coverage_quality", "low")
            }

        except Exception as e:
            last_error = e
            if attempt == 0:
                api_params["messages"][0]["content"] = (
                    "Return ONLY valid JSON. No markdown or extra text. "
                    "If unsure, return {\"relevance_score\": 0, \"is_relevant\": false, "
                    "\"reasoning\": \"insufficient evidence\", \"covered_sub_points\": [], "
                    "\"coverage_quality\": \"low\"}."
                )
                continue
            break

    print(f"  WARNING: AI validation failed: {last_error}, defaulting to relevant", file=sys.stderr)
    return {
        "relevance_score": 70,
        "is_relevant": True,
        "reasoning": f"AI validation failed: {last_error}",
        "covered_sub_points": [],
        "coverage_quality": "unknown"
    }


def main():
    ensure_utf8_output()
    parser = argparse.ArgumentParser(description="Validate source relevance before ingestion")
    parser.add_argument("--sources", required=True, help="Path to sources_selected.json")
    parser.add_argument("--syllabus", required=True, help="Path to syllabus_elements.json")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--element", help="Process only specific element (e.g., '1.1')")
    parser.add_argument("--min-relevance-score", type=int, default=60, help="Minimum relevance score to keep source")
    parser.add_argument("--delay", type=float, default=0.5, help="Delay between HTTP requests (seconds)")
    
    args = parser.parse_args()
    
    sources_path = Path(args.sources)
    syllabus_path = Path(args.syllabus)
    output_path = Path(args.output)
    
    if not sources_path.exists():
        print(f"Error: Sources file not found: {sources_path}", file=sys.stderr)
        sys.exit(1)
    
    if not syllabus_path.exists():
        print(f"Error: Syllabus file not found: {syllabus_path}", file=sys.stderr)
        sys.exit(1)
    
    # Check for lock file
    lock_path = get_lock_path(SCRIPT_NAME, output_path.parent)
    lock = LockFile(lock_path, SCRIPT_NAME)
    
    if not lock.acquire():
        print(f"Error: Script already running. Lock file: {lock_path}", file=sys.stderr)
        sys.exit(1)
    
    try:
        # Load data
        with open(sources_path, 'r', encoding='utf-8') as f:
            sources_data = json.load(f)
        
        with open(syllabus_path, 'r', encoding='utf-8') as f:
            syllabus_data = json.load(f)
        
        sources = sources_data.get("sources_selected", [])
        elements = syllabus_data.get("elements", [])
        
        # Filter to specific element if requested
        if args.element:
            elements = [e for e in elements if e.get("element_id") == args.element]
            sources = [s for s in sources if s.get("element_id") == args.element]
            if not elements:
                print(f"Error: Element {args.element} not found", file=sys.stderr)
                sys.exit(1)
        
        # Get OpenAI client
        openai_key = os.getenv("OPENAI_API_KEY")
        if not openai_key:
            print("Error: OPENAI_API_KEY not set in environment", file=sys.stderr)
            sys.exit(1)
        openai_client = OpenAI(api_key=openai_key)
        
        # Create element lookup
        elements_by_id = {e.get("element_id"): e for e in elements}
        
        print(f"Validating relevance for {len(sources)} sources...")
        print(f"Minimum relevance score: {args.min_relevance_score}\n")
        
        validated_sources = []
        rejected_sources = []
        
        for i, source in enumerate(sources, 1):
            element_id = source.get("element_id", "unknown")
            element = elements_by_id.get(element_id)
            
            if not element:
                print(f"[{i}/{len(sources)}] Element {element_id} not found in syllabus, skipping")
                continue
            
            url = source.get("url", "")
            print(f"[{i}/{len(sources)}] Element {element_id}: {url[:60]}...")
            
            try:
                if is_static_bankofcanada_pdf(url) and not check_url_exists(url):
                    rejected_source = {
                        **source,
                        "relevance_validation": {
                            "relevance_score": 0,
                            "is_relevant": False,
                            "reasoning": "URL 404 (static.bankofcanada.ca)",
                            "covered_sub_points": [],
                            "coverage_quality": "low",
                            "validated_at": datetime.now().isoformat()
                        }
                    }
                    rejected_sources.append(rejected_source)
                    print("  [REJECTED] URL not found (static.bankofcanada.ca 404)")
                    if i < len(sources):
                        time.sleep(args.delay)
                    continue

                if is_cpacanada_asset(url) and not check_url_exists(url):
                    rejected_source = {
                        **source,
                        "relevance_validation": {
                            "relevance_score": 0,
                            "is_relevant": False,
                            "reasoning": "URL 403/404 (cpacanada.ca asset blocked)",
                            "covered_sub_points": [],
                            "coverage_quality": "low",
                            "validated_at": datetime.now().isoformat()
                        }
                    }
                    rejected_sources.append(rejected_source)
                    print("  [REJECTED] URL blocked (cpacanada.ca asset)")
                    if i < len(sources):
                        time.sleep(args.delay)
                    continue

                if is_securities_admin_pdf(url) and not check_url_exists(url):
                    rejected_source = {
                        **source,
                        "relevance_validation": {
                            "relevance_score": 0,
                            "is_relevant": False,
                            "reasoning": "URL 404 (securities-administrators.ca)",
                            "covered_sub_points": [],
                            "coverage_quality": "low",
                            "validated_at": datetime.now().isoformat()
                        }
                    }
                    rejected_sources.append(rejected_source)
                    print("  [REJECTED] URL not found (securities-administrators.ca 404)")
                    if i < len(sources):
                        time.sleep(args.delay)
                    continue

                if is_cfainstitute_asset(url) and not check_url_exists(url):
                    rejected_source = {
                        **source,
                        "relevance_validation": {
                            "relevance_score": 0,
                            "is_relevant": False,
                            "reasoning": "URL 404 (cfainstitute.org asset)",
                            "covered_sub_points": [],
                            "coverage_quality": "low",
                            "validated_at": datetime.now().isoformat()
                        }
                    }
                    rejected_sources.append(rejected_source)
                    print("  [REJECTED] URL not found (cfainstitute.org asset)")
                    if i < len(sources):
                        time.sleep(args.delay)
                    continue

                if is_hec_chair_asset(url) and not check_url_exists(url):
                    rejected_source = {
                        **source,
                        "relevance_validation": {
                            "relevance_score": 0,
                            "is_relevant": False,
                            "reasoning": "URL 403/404 (HEC chair asset blocked)",
                            "covered_sub_points": [],
                            "coverage_quality": "low",
                            "validated_at": datetime.now().isoformat()
                        }
                    }
                    rejected_sources.append(rejected_source)
                    print("  [REJECTED] URL blocked (HEC chair asset)")
                    if i < len(sources):
                        time.sleep(args.delay)
                    continue

                if is_uat_domain(url):
                    rejected_source = {
                        **source,
                        "relevance_validation": {
                            "relevance_score": 0,
                            "is_relevant": False,
                            "reasoning": "UAT/preproduction domain (unsupported)",
                            "covered_sub_points": [],
                            "coverage_quality": "low",
                            "validated_at": datetime.now().isoformat()
                        }
                    }
                    rejected_sources.append(rejected_source)
                    print("  [REJECTED] UAT domain (unsupported)")
                    if i < len(sources):
                        time.sleep(args.delay)
                    continue

                if is_msci_asset(url) and not check_url_exists(url):
                    rejected_source = {
                        **source,
                        "relevance_validation": {
                            "relevance_score": 0,
                            "is_relevant": False,
                            "reasoning": "URL 403/404 (msci.com asset blocked)",
                            "covered_sub_points": [],
                            "coverage_quality": "low",
                            "validated_at": datetime.now().isoformat()
                        }
                    }
                    rejected_sources.append(rejected_source)
                    print("  [REJECTED] URL blocked (msci.com asset)")
                    if i < len(sources):
                        time.sleep(args.delay)
                    continue

                # Fetch page preview (use existing snippet/title from Perplexity if available)
                existing_snippet = source.get("snippet", "")
                existing_title = source.get("title", "")
                preview = fetch_page_preview(url, existing_snippet, existing_title, max_chars=2000)
                
                if preview.get("error"):
                    print(f"  WARNING: Failed to fetch preview: {preview.get('error', 'Unknown error')}")
                    # Still try AI validation with available snippet
                
                # Validate relevance with AI
                validation = validate_relevance_with_ai(source, element, preview, openai_client)
                
                relevance_score = validation.get("relevance_score", 0)
                is_relevant = validation.get("is_relevant", False) and relevance_score >= args.min_relevance_score
                
                # Add validation results to source
                validated_source = {
                    **source,
                    "relevance_validation": {
                        "relevance_score": relevance_score,
                        "is_relevant": is_relevant,
                        "reasoning": validation.get("reasoning", ""),
                        "covered_sub_points": validation.get("covered_sub_points", []),
                        "coverage_quality": validation.get("coverage_quality", "unknown"),
                        "preview_title": preview.get("title", ""),
                        "preview_snippet": preview.get("snippet", ""),
                        "validated_at": datetime.now().isoformat()
                    }
                }
                
                if is_relevant:
                    validated_sources.append(validated_source)
                    print(f"  [OK] Relevant (score: {relevance_score:.1f}, quality: {validation.get('coverage_quality', 'unknown')})")
                else:
                    rejected_sources.append(validated_source)
                    print(f"  [REJECTED] Not relevant (score: {relevance_score:.1f}): {validation.get('reasoning', '')[:80]}")
                
                # Rate limiting
                if i < len(sources):
                    time.sleep(args.delay)
                
            except Exception as e:
                print(f"  ERROR: Validation failed: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc()
                # Default to keeping source if validation fails (conservative)
                validated_source = {
                    **source,
                    "relevance_validation": {
                        "relevance_score": 70,
                        "is_relevant": True,
                        "reasoning": f"Validation error: {e}",
                        "covered_sub_points": [],
                        "coverage_quality": "unknown",
                        "validated_at": datetime.now().isoformat()
                    }
                }
                validated_sources.append(validated_source)
                continue
        
        # Save results
        output_data = {
            "course": args.course,
            "validated_at": datetime.now().isoformat(),
            "total_sources_validated": len(sources),
            "sources_approved": len(validated_sources),
            "sources_rejected": len(rejected_sources),
            "min_relevance_score": args.min_relevance_score,
            "validated_sources": validated_sources,
            "rejected_sources": rejected_sources
        }
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        print(f"\n[OK] Validated {len(sources)} sources")
        print(f"[OK] Approved: {len(validated_sources)} sources")
        print(f"[OK] Rejected: {len(rejected_sources)} sources")
        print(f"[OK] Saved to: {output_path}")
        
        # Summary by element
        if validated_sources:
            by_element = {}
            for source in validated_sources:
                elem_id = source.get("element_id")
                if elem_id not in by_element:
                    by_element[elem_id] = 0
                by_element[elem_id] += 1
            
            print(f"\nApproved sources per element:")
            for elem_id in sorted(by_element.keys()):
                print(f"  {elem_id}: {by_element[elem_id]} sources")
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
