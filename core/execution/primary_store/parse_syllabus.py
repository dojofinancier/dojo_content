#!/usr/bin/env python3
"""
Parse ERCI syllabus PDF into structured JSON format.
Extracts all elements (1.1 through 9.12) with their details.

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
    import sys
    utils_path = Path(__file__).parent
    sys.path.insert(0, str(utils_path))
    from utils import LockFile, check_model_before_api_call, get_lock_path

SCRIPT_NAME = "parse_syllabus"


def extract_text_from_pdf(pdf_path: Path) -> str:
    """Extract text from PDF using pdfplumber."""
    print(f"Extracting text from {pdf_path.name}...")
    
    full_text = []
    with pdfplumber.open(pdf_path) as pdf:
        print(f"  PDF has {len(pdf.pages)} pages")
        for page_num, page in enumerate(pdf.pages, 1):
            text = page.extract_text()
            if text:
                full_text.append(f"--- Page {page_num} ---\n{text}\n")
    
    return "\n".join(full_text)


def parse_elements_with_ai(text: str, course: str) -> List[Dict]:
    """
    Use AI to parse syllabus text into structured elements.
    
    This uses GPT-5-mini to intelligently extract:
    - Element IDs (1.1, 1.2, etc.)
    - Titles
    - Descriptions
    - Cognitive levels
    - Sub-points
    - Keywords
    """
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        raise ValueError("OPENAI_API_KEY not set in environment")
    
    client = OpenAI(api_key=openai_key)
    
    # Don't truncate - the PDF is only ~38k chars, we need all of it
    text_for_parsing = text
    
    prompt = f"""You are parsing the ERCI (Examen réglementaire canadien sur les investissements) syllabus PDF.

CRITICAL: Extract ALL elements from the syllabus. There should be approximately 98-99 elements total (elements like 1.1, 1.2, 1.3... through 9.12). Do not skip any elements.

Each element should have:
- element_id: The ID like "1.1", "2.3", etc.
- section_id: The section number (1-9)
- section_title: The full section title
- title: The element title
- description: Full description of what the element covers
- cognitive_level: One of "connaître", "comprendre", "mettre en application", "analyser"
- sub_points: Array of sub-points/bullet points for this element
- keywords_fr: Array of French keywords (5-10 keywords)
- keywords_en: Array of English keywords (5-10 keywords)
- exam_weight: Number of questions for this element (if specified)

The syllabus text is below. Extract ALL elements systematically:

{text_for_parsing}

Return ONLY valid JSON object with an "elements" key containing the array. Format:
{{
  "elements": [
    {{
      "element_id": "1.1",
      "section_id": "1",
      "section_title": "Aperçu du cadre de réglementation des valeurs mobilières au Canada",
      "title": "Comprendre le rôle et le pouvoir des ACVM...",
      "description": "...",
      "cognitive_level": "comprendre",
      "sub_points": ["Point 1", "Point 2"],
      "keywords_fr": ["ACVM", "valeurs mobilières"],
      "keywords_en": ["CSA", "securities"],
      "exam_weight": 11
    }},
    ...
  ]
}}
"""
    
    print("  Using AI to parse syllabus structure...")
    
    # Validate model before API call
    model = check_model_before_api_call("gpt-5-mini", SCRIPT_NAME)
    
    # Use streaming to handle large responses
    # GPT-5-mini only supports temperature=1 (default), so we omit it
    api_params = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a precise JSON parser. Return only valid JSON, no markdown. Wrap the array in a JSON object with key 'elements'."},
            {"role": "user", "content": prompt}
        ],
        "response_format": {"type": "json_object"},  # Force JSON mode
        "max_completion_tokens": 32000  # Large token limit for all 99 elements (GPT-5 uses max_completion_tokens)
    }
    
    # Only add temperature for non-GPT-5-mini models
    if "gpt-5-mini" not in model.lower():
        api_params["temperature"] = 0.1  # Low temperature for consistency
    
    response = client.chat.completions.create(**api_params)
    
    result_text = response.choices[0].message.content
    
    # Parse JSON response
    try:
        # GPT-5-mini with json_object returns a JSON object, might wrap array
        parsed = json.loads(result_text)
        if isinstance(parsed, dict) and "elements" in parsed:
            elements = parsed["elements"]
        elif isinstance(parsed, list):
            elements = parsed
        else:
            # Try to find array in the response
            elements = parsed.get("elements", [])
        
        if not elements:
            print(f"  WARNING: No elements found in response", file=sys.stderr)
            print(f"  Response keys: {list(parsed.keys()) if isinstance(parsed, dict) else 'not a dict'}", file=sys.stderr)
        
        print(f"  Parsed {len(elements)} elements")
        
        # Warn if we got fewer than expected
        if len(elements) < 90:
            print(f"  WARNING: Expected ~99 elements but only got {len(elements)}. Response may have been truncated.", file=sys.stderr)
            print(f"  Response length: {len(result_text)} chars", file=sys.stderr)
        
        return elements
        
    except json.JSONDecodeError as e:
        print(f"  ERROR: Failed to parse AI response as JSON: {e}", file=sys.stderr)
        print(f"  Response length: {len(result_text)} chars", file=sys.stderr)
        print(f"  Response preview (first 1000 chars): {result_text[:1000]}", file=sys.stderr)
        # Try to extract partial JSON if possible
        try:
            # Look for the start of the elements array
            start_idx = result_text.find('"elements"')
            if start_idx > 0:
                # Try to find a valid JSON structure
                bracket_start = result_text.find('[', start_idx)
                if bracket_start > 0:
                    # Count brackets to find where array might end
                    bracket_count = 0
                    for i in range(bracket_start, min(bracket_start + 50000, len(result_text))):
                        if result_text[i] == '[':
                            bracket_count += 1
                        elif result_text[i] == ']':
                            bracket_count -= 1
                            if bracket_count == 0:
                                partial_json = result_text[:i+1]
                                parsed = json.loads(partial_json)
                                if isinstance(parsed, dict) and "elements" in parsed:
                                    elements = parsed["elements"]
                                    print(f"  WARNING: Extracted partial response with {len(elements)} elements", file=sys.stderr)
                                    return elements
        except:
            pass
        raise


def parse_elements_fallback(text: str) -> List[Dict]:
    """
    Fallback parser using regex patterns.
    Less accurate but works if AI fails.
    """
    print("  Using fallback regex parser...")
    elements = []
    
    # Pattern to match element IDs like "1.1", "2.3", etc.
    element_pattern = r'(\d+)\.(\d+)[\s\.:]+(.+?)(?=\d+\.\d+|$)'
    
    matches = re.finditer(element_pattern, text, re.MULTILINE | re.DOTALL)
    
    for match in matches:
        section_id = match.group(1)
        sub_id = match.group(2)
        content = match.group(3).strip()
        
        element_id = f"{section_id}.{sub_id}"
        
        # Extract title (first line or first sentence)
        lines = content.split('\n')
        title = lines[0].strip() if lines else "Untitled"
        
        # Extract sub-points (lines starting with bullet or dash)
        sub_points = []
        for line in lines[1:]:
            line = line.strip()
            if line and (line.startswith('-') or line.startswith('•') or line.startswith('*')):
                sub_points.append(line.lstrip('-•* ').strip())
        
        elements.append({
            "element_id": element_id,
            "section_id": section_id,
            "section_title": "",  # Will need manual review
            "title": title[:200],  # Truncate long titles
            "description": content[:500] if len(content) > 200 else content,
            "cognitive_level": "comprendre",  # Default
            "sub_points": sub_points[:10],  # Limit sub-points
            "keywords_fr": [],
            "keywords_en": [],
            "exam_weight": None,
            "status": "todo"
        })
    
    print(f"  Extracted {len(elements)} elements with fallback parser")
    return elements


def enrich_elements(elements: List[Dict], course_config: Dict) -> List[Dict]:
    """Enrich elements with exam weights from course config."""
    exam_weights = course_config.get("exam_weights", {})
    
    for element in elements:
        section_id = element.get("section_id")
        if section_id:
            # Map section to exam weight
            weight_key = f"element_{section_id}"
            if weight_key in exam_weights:
                element["exam_weight"] = exam_weights[weight_key]
        
        # Set default status
        if "status" not in element:
            element["status"] = "todo"
    
    return elements


def main():
    parser = argparse.ArgumentParser(description="Parse ERCI syllabus PDF into structured JSON")
    parser.add_argument("--input", required=True, help="Path to syllabus PDF")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--use-ai", action="store_true", default=True, help="Use AI parsing (default: True)")
    parser.add_argument("--fallback", action="store_true", help="Use fallback regex parser if AI fails")
    
    args = parser.parse_args()
    
    pdf_path = Path(args.input)
    output_path = Path(args.output)
    
    if not pdf_path.exists():
        print(f"Error: PDF file not found: {pdf_path}", file=sys.stderr)
        sys.exit(1)
    
    # Load course config for exam weights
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
        # Step 1: Extract text from PDF
        text = extract_text_from_pdf(pdf_path)
        
        # Step 2: Parse elements
        if args.use_ai:
            try:
                elements = parse_elements_with_ai(text, args.course)
            except Exception as e:
                print(f"  AI parsing failed: {e}", file=sys.stderr)
                if args.fallback:
                    elements = parse_elements_fallback(text)
                else:
                    raise
        else:
            elements = parse_elements_fallback(text)
        
        # Step 3: Enrich with exam weights
        elements = enrich_elements(elements, course_config)
        
        # Step 4: Create output structure
        output_data = {
            "course": args.course,
            "syllabus_version": "Janvier 2025",
            "source_file": str(pdf_path),
            "parsed_at": datetime.now().isoformat(),
            "total_elements": len(elements),
            "elements": elements
        }
        
        # Step 5: Save to JSON
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        # Step 6: Sync to database (if Supabase available)
        synced_to_db = False
        if create_client:
            try:
                supabase_url = os.getenv("SUPABASE_URL")
                supabase_key = os.getenv("SUPABASE_KEY")
                
                if supabase_url and supabase_key:
                    supabase = create_client(supabase_url, supabase_key)
                    
                    # Upsert elements to database
                    for element in elements:
                        # Prepare element for database (handle JSONB fields)
                        db_element = {
                            "element_id": element.get("element_id"),
                            "section_id": element.get("section_id"),
                            "section_title": element.get("section_title"),
                            "title": element.get("title"),
                            "description": element.get("description"),
                            "cognitive_level": element.get("cognitive_level"),
                            "sub_points": json.dumps(element.get("sub_points", [])) if element.get("sub_points") else None,
                            "keywords_fr": element.get("keywords_fr", []),
                            "keywords_en": element.get("keywords_en", []),
                            "exam_weight": element.get("exam_weight"),
                            "status": element.get("status", "todo"),
                            "coverage_score": element.get("coverage_score"),
                            "updated_at": datetime.now().isoformat()
                        }
                        
                        # Remove None values
                        db_element = {k: v for k, v in db_element.items() if v is not None}
                        
                        # Upsert (insert or update)
                        supabase.table("syllabus_elements").upsert(db_element).execute()
                    
                    synced_to_db = True
                    print(f"[OK] Synced {len(elements)} elements to database")
            except Exception as e:
                print(f"  Warning: Database sync failed: {e}", file=sys.stderr)
                print(f"  Continuing with JSON-only storage...", file=sys.stderr)
        
        print(f"\n[OK] Parsed {len(elements)} elements")
        print(f"[OK] Saved to: {output_path}")
        if synced_to_db:
            print(f"[OK] Synced to Supabase database")
        
        # Print summary by section
        sections = {}
        for elem in elements:
            section = elem.get("section_id", "unknown")
            if section not in sections:
                sections[section] = []
            sections[section].append(elem["element_id"])
        
        print(f"\nElements by section:")
        for section in sorted(sections.keys(), key=lambda x: int(x) if x.isdigit() else 999):
            print(f"  Section {section}: {len(sections[section])} elements ({min(sections[section])} - {max(sections[section])})")
        
        return output_data
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
