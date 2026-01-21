#!/usr/bin/env python3
"""
Secondary pass to enrich sub_points for each syllabus element.
Uses GPT-5 to thoroughly extract all sub-points from the PDF.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

try:
    import pdfplumber
except ImportError:
    print("Error: pdfplumber not installed. Install with: pip install pdfplumber", file=sys.stderr)
    sys.exit(1)

try:
    from openai import OpenAI
except ImportError:
    print("Error: openai not installed. Install with: pip install openai", file=sys.stderr)
    sys.exit(1)

try:
    from supabase import create_client, Client
except ImportError:
    print("Warning: supabase-py not installed. Database sync will be skipped.", file=sys.stderr)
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

SCRIPT_NAME = "enrich_sub_points"


def extract_element_text_from_pdf(pdf_path: Path, element_id: str, full_text: str) -> str:
    """
    Extract the text section for a specific element from the PDF.
    Finds the element ID and extracts surrounding text with more context.
    """
    # Find the element in the text - look for patterns like "1.1", "1.1.", "1.1 ", etc.
    patterns = [
        rf'\b{re.escape(element_id)}\b',  # Word boundary match
        rf'{re.escape(element_id)}[^\d]',  # Followed by non-digit
        rf'{re.escape(element_id)}\.',     # Followed by period
    ]
    
    match = None
    for pattern in patterns:
        match = re.search(pattern, full_text, re.IGNORECASE)
        if match:
            break
    
    if not match:
        return ""
    
    start_pos = max(0, match.start() - 200)  # Include 200 chars before for context
    
    # Find the next element ID to determine end
    # Look for next element (e.g., if we're at 1.1, look for 1.2)
    section, sub = element_id.split('.')
    next_element_id = f"{section}.{int(sub) + 1}"
    next_patterns = [
        rf'\b{re.escape(next_element_id)}\b',
        rf'{re.escape(next_element_id)}[^\d]',
    ]
    
    end_pos = len(full_text)
    for pattern in next_patterns:
        next_match = re.search(pattern, full_text[start_pos:], re.IGNORECASE)
        if next_match:
            end_pos = start_pos + next_match.start()
            break
    
    # If no next element found, look for any next element ID
    if end_pos == len(full_text):
        next_pattern = r'(\d+\.\d+)[^\d]'
        next_match = re.search(next_pattern, full_text[start_pos + 500:])
        if next_match:
            end_pos = start_pos + 500 + next_match.start()
        else:
            end_pos = min(start_pos + 8000, len(full_text))  # Take up to 8000 chars
    
    element_text = full_text[start_pos:end_pos].strip()
    return element_text


def enrich_element_sub_points(element: Dict, element_text: str, openai_client: OpenAI) -> Dict:
    """
    Use GPT-5 to thoroughly extract all sub-points for an element.
    """
    element_id = element.get("element_id", "")
    title = element.get("title", "")
    current_sub_points = element.get("sub_points", [])
    description = element.get("description", "")
    
    prompt = f"""You are analyzing a syllabus element from the ERCI (Examen réglementaire canadien sur les investissements) exam.

Element ID: {element_id}
Title: {title}
Description: {description}

Current sub-points extracted (may be incomplete):
{json.dumps(current_sub_points, indent=2, ensure_ascii=False)}

Original PDF text for this element:
{element_text[:4000]}  # Limit to avoid token limits

Your task:
1. Extract ALL sub-points, bullet points, and detailed requirements from the original PDF text
2. Be THOROUGH and COMPLETE - include every detail, requirement, specification, and nuance mentioned
3. Preserve the exact wording and structure from the PDF when possible
4. Include any nested points, sub-requirements, or sub-bullets
5. If the current sub-points are missing items, you MUST add them - be comprehensive
6. If the current sub-points have incorrect or incomplete wording, correct and expand them to match the PDF
7. Look for ALL details: specific numbers, dates, percentages, lists, examples, etc.
8. Break down complex points into separate sub-points if they contain multiple requirements

Return a JSON object with:
{{
  "sub_points": [
    "Complete sub-point 1 with all details",
    "Complete sub-point 2 with all details",
    ...
  ],
  "notes": "Any observations about completeness or changes made"
}}

Return ONLY valid JSON, no markdown, no explanation outside JSON.
"""
    
    # Use GPT-5 (full model) for this quality pass
    model = "gpt-5"
    
    # Validate model (allow gpt-5 for this exceptional quality pass)
    validated_model = check_model_before_api_call(model, SCRIPT_NAME, allow_gpt5=True)
    
    api_params = {
        "model": validated_model,
        "messages": [
            {"role": "system", "content": "You are a precise syllabus parser. Extract all sub-points thoroughly from the PDF text. Return only valid JSON."},
            {"role": "user", "content": prompt}
        ],
        "response_format": {"type": "json_object"},
        "max_completion_tokens": 8000  # Allow for detailed sub-points
    }
    
    # GPT-5 models don't support custom temperature, so we omit it
    # (Both gpt-5 and gpt-5-mini only support default temperature=1)
    
    try:
        response = openai_client.chat.completions.create(**api_params)
        result_text = response.choices[0].message.content
        
        parsed = json.loads(result_text)
        enriched_sub_points = parsed.get("sub_points", [])
        notes = parsed.get("notes", "")
        
        return {
            "sub_points": enriched_sub_points,
            "notes": notes,
            "original_count": len(current_sub_points),
            "enriched_count": len(enriched_sub_points)
        }
        
    except Exception as e:
        print(f"  ERROR: Failed to enrich element {element_id}: {e}", file=sys.stderr)
        return {
            "sub_points": current_sub_points,  # Keep original on error
            "notes": f"Error during enrichment: {str(e)}",
            "original_count": len(current_sub_points),
            "enriched_count": len(current_sub_points)
        }


def main():
    parser = argparse.ArgumentParser(description="Enrich sub_points for syllabus elements using GPT-5")
    parser.add_argument("--syllabus", required=True, help="Path to syllabus_elements.json")
    parser.add_argument("--pdf", required=True, help="Path to syllabus PDF")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--element", help="Process only specific element (e.g., '1.1')")
    parser.add_argument("--dry-run", action="store_true", help="Don't save changes, just show what would be updated")
    
    args = parser.parse_args()
    
    syllabus_path = Path(args.syllabus)
    pdf_path = Path(args.pdf)
    output_path = Path(args.output)
    
    if not syllabus_path.exists():
        print(f"Error: Syllabus file not found: {syllabus_path}", file=sys.stderr)
        sys.exit(1)
    
    if not pdf_path.exists():
        print(f"Error: PDF file not found: {pdf_path}", file=sys.stderr)
        sys.exit(1)
    
    # Get OpenAI API key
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
        # Load syllabus elements
        with open(syllabus_path, 'r', encoding='utf-8') as f:
            syllabus_data = json.load(f)
        
        elements = syllabus_data.get("elements", [])
        
        # Filter to specific element if requested
        if args.element:
            elements = [e for e in elements if e.get("element_id") == args.element]
            if not elements:
                print(f"Error: Element {args.element} not found", file=sys.stderr)
                sys.exit(1)
        
        # Extract full PDF text once
        print(f"Extracting text from PDF...")
        full_text = []
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    full_text.append(text)
        full_text = "\n".join(full_text)
        
        print(f"Enriching sub_points for {len(elements)} element(s) using GPT-5...\n")
        
        enriched_count = 0
        total_improvements = 0
        
        for i, element in enumerate(elements, 1):
            element_id = element.get("element_id", "unknown")
            print(f"[{i}/{len(elements)}] Processing element {element_id}...")
            
            # Extract element-specific text from PDF
            element_text = extract_element_text_from_pdf(pdf_path, element_id, full_text)
            
            if not element_text:
                print(f"  WARNING: Could not find text for element {element_id}", file=sys.stderr)
                continue
            
            # Enrich sub_points
            result = enrich_element_sub_points(element, element_text, openai_client)
            
            original_count = result["original_count"]
            enriched_count_new = result["enriched_count"]
            
            if enriched_count_new > original_count:
                element["sub_points"] = result["sub_points"]
                improvement = enriched_count_new - original_count
                total_improvements += improvement
                enriched_count += 1
                print(f"  [OK] Enriched: {original_count} -> {enriched_count_new} sub-points (+{improvement})")
                if result.get("notes"):
                    # Handle Unicode in notes by encoding safely
                    try:
                        notes = result['notes']
                        print(f"  Notes: {notes}")
                    except UnicodeEncodeError:
                        # Fallback: encode and replace problematic chars
                        notes = result['notes'].encode('ascii', 'replace').decode('ascii')
                        print(f"  Notes: {notes}")
            else:
                print(f"  [OK] No change: {original_count} sub-points")
            
            # Rate limiting
            import time
            time.sleep(0.5)  # Small delay between API calls
        
        # Update syllabus data
        syllabus_data["elements"] = elements
        syllabus_data["enriched_at"] = datetime.now().isoformat()
        syllabus_data["enrichment_summary"] = {
            "elements_enriched": enriched_count,
            "total_improvements": total_improvements,
            "total_elements": len(elements)
        }
        
        if not args.dry_run:
            # Save to JSON
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(syllabus_data, f, indent=2, ensure_ascii=False)
            
            # Update database
            if create_client:
                try:
                    supabase_url = os.getenv("SUPABASE_URL")
                    supabase_key = os.getenv("SUPABASE_KEY")
                    
                    if supabase_url and supabase_key:
                        supabase = create_client(supabase_url, supabase_key)
                        
                        for element in elements:
                            db_update = {
                                "element_id": element.get("element_id"),
                                "sub_points": json.dumps(element.get("sub_points", [])),
                                "updated_at": datetime.now().isoformat()
                            }
                            supabase.table("syllabus_elements").update(db_update).eq("element_id", element.get("element_id")).execute()
                        
                        print(f"\n[OK] Updated database with enriched sub_points")
                except Exception as e:
                    print(f"  Warning: Database update failed: {e}", file=sys.stderr)
            
            print(f"\n[OK] Enriched {enriched_count} elements")
            print(f"[OK] Total improvements: +{total_improvements} sub-points")
            print(f"[OK] Saved to: {output_path}")
        else:
            print(f"\n[DRY RUN] Would enrich {enriched_count} elements")
            print(f"[DRY RUN] Would add {total_improvements} sub-points")
            print(f"[DRY RUN] No changes saved")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
