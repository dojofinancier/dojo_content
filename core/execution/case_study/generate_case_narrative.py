#!/usr/bin/env python3
"""
Generate case study narratives for NEGP.
Combines persona and financial profile into a professional case study document.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional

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
    import anthropic
except ImportError:
    print("Error: anthropic not installed. Install with: pip install anthropic", file=sys.stderr)
    sys.exit(1)

# Try to load dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


class CostTracker:
    """Track API costs for Claude models."""

    PRICING = {
        "claude-opus-4-5-20251101": {"input": 15.00, "output": 75.00},
        "claude-sonnet-4-20250514": {"input": 3.00, "output": 15.00},
    }

    def __init__(self, model: str = "claude-opus-4-5-20251101"):
        self.model = model
        self.input_tokens = 0
        self.output_tokens = 0

    def add_usage(self, input_tokens: int, output_tokens: int):
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens

    def get_breakdown(self) -> Dict:
        pricing = self.PRICING.get(self.model, self.PRICING["claude-opus-4-5-20251101"])
        input_cost = (self.input_tokens / 1_000_000) * pricing["input"]
        output_cost = (self.output_tokens / 1_000_000) * pricing["output"]
        return {
            "model": self.model,
            "input": f"${input_cost:.4f}",
            "output": f"${output_cost:.4f}",
            "total": f"${input_cost + output_cost:.4f}"
        }

    def get_summary(self) -> str:
        breakdown = self.get_breakdown()
        model_short = "Opus" if "opus" in self.model else "Sonnet"
        return f"""
Cost Summary ({model_short}):
  Input:  {self.input_tokens:,} tokens ({breakdown['input']})
  Output: {self.output_tokens:,} tokens ({breakdown['output']})
  Total: {breakdown['total']}
"""


def generate_case_narrative(
    persona_file: Path,
    financial_profile_file: Path,
    output_file: Optional[Path] = None,
    case_number: int = 1,
    model: str = "claude-opus-4-5-20251101"  # Default to Opus for quality
) -> Dict:
    """
    Generate a case study narrative from persona and financial profile.

    Args:
        persona_file: Path to persona JSON file
        financial_profile_file: Path to financial profile JSON file
        output_file: Path to save output
        case_number: Case number for title
        model: Claude model to use

    Returns:
        Dictionary with narrative and metadata
    """
    cost_tracker = CostTracker(model=model)
    model_short = "Opus 4.5" if "opus" in model else "Sonnet 4"
    workspace_root = Path(__file__).parent.parent.parent.parent

    # Load inputs
    if not persona_file.exists():
        raise FileNotFoundError(f"Persona file not found: {persona_file}")
    if not financial_profile_file.exists():
        raise FileNotFoundError(f"Financial profile file not found: {financial_profile_file}")

    with open(persona_file, 'r', encoding='utf-8') as f:
        persona_data = json.load(f)

    with open(financial_profile_file, 'r', encoding='utf-8') as f:
        financial_data = json.load(f)

    case_id = persona_data.get('case_id', 'unknown')
    chapters = persona_data.get('theme', {}).get('chapters', [])
    persona = persona_data.get('persona', {})
    financial_profile = financial_data.get('financial_profile', {})

    print(f"\n{'='*60}")
    print(f"Generating Case Study Narrative")
    print(f"{'='*60}")
    print(f"Case ID: {case_id}")
    print(f"Case Number: {case_number}")
    print(f"Chapters: {chapters}")
    print(f"Model: Claude {model_short}")
    print()

    # Initialize Anthropic client
    anthropic_key = os.getenv("CLAUDE_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    if not anthropic_key:
        raise ValueError("CLAUDE_API_KEY or ANTHROPIC_API_KEY must be set")

    anthropic_client = anthropic.Anthropic(api_key=anthropic_key)

    # Load prompt template
    prompt_path = workspace_root / "core/prompts/case_study/generate_case_narrative.txt"
    if not prompt_path.exists():
        raise FileNotFoundError(f"Prompt template not found: {prompt_path}")
    prompt_template = prompt_path.read_text(encoding='utf-8')

    # Format prompt
    prompt = prompt_template.format(
        persona_json=json.dumps(persona, indent=2, ensure_ascii=False),
        financial_profile_json=json.dumps(financial_profile, indent=2, ensure_ascii=False),
        chapters=", ".join(map(str, chapters))
    )

    # Generate with Claude
    print(f"Generating narrative with Claude {model_short}...")

    message = anthropic_client.messages.create(
        model=model,
        max_tokens=16384,  # Increased for longer narrative responses
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ]
    )

    cost_tracker.add_usage(
        message.usage.input_tokens,
        message.usage.output_tokens
    )

    # Parse response
    response_text = message.content[0].text

    if "```json" in response_text:
        json_start = response_text.find("```json") + 7
        json_end = response_text.find("```", json_start)
        response_text = response_text[json_start:json_end].strip()
    elif "```" in response_text:
        json_start = response_text.find("```") + 3
        json_end = response_text.find("```", json_start)
        response_text = response_text[json_start:json_end].strip()

    # Try to fix common JSON issues
    # Remove any trailing commas before closing braces/brackets
    response_text = re.sub(r',(\s*[}\]])', r'\1', response_text)
    
    # Ensure proper UTF-8 encoding
    if isinstance(response_text, bytes):
        response_text = response_text.decode('utf-8', errors='replace')
    
    try:
        narrative_data = json.loads(response_text)
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON response: {e}", file=sys.stderr)
        print(f"Error at position: {e.pos}", file=sys.stderr)
        # Save the problematic response for debugging
        debug_file = output_file.parent / "narrative_debug_response.txt" if output_file else None
        if debug_file:
            debug_file.parent.mkdir(parents=True, exist_ok=True)
            debug_file.write_text(response_text, encoding='utf-8')
            print(f"Full response saved to: {debug_file}", file=sys.stderr)
        print(f"Response text (first 2000 chars): {response_text[:2000]}...", file=sys.stderr)
        raise

    # Build output
    output_data = {
        "case_id": case_id,
        "case_number": case_number,
        "generated_at": datetime.now().isoformat(),
        "model": model,
        "model_short": model_short,
        "chapters": chapters,
        "narrative": narrative_data,
        "source_files": {
            "persona": str(persona_file),
            "financial_profile": str(financial_profile_file)
        },
        "cost": cost_tracker.get_breakdown(),
        "usage": {
            "input_tokens": cost_tracker.input_tokens,
            "output_tokens": cost_tracker.output_tokens
        }
    }

    # Save output
    if output_file is None:
        output_dir = workspace_root / "courses/negp/output/case_study"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_file = output_dir / f"narrative_{case_id}.json"

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(output_data, indent=2, ensure_ascii=False), encoding='utf-8')

    # Also save markdown version
    markdown_file = output_file.with_suffix('.md')
    full_markdown = narrative_data.get('full_text_markdown', '')
    if full_markdown:
        markdown_file.write_text(full_markdown, encoding='utf-8')
        print(f"  Markdown saved to: {markdown_file}")

    # Summary
    word_count = narrative_data.get('word_count', 0)
    testable_elements = len(narrative_data.get('key_testable_elements', []))

    print(f"\n[OK] Narrative generated successfully")
    print(f"  Title: {narrative_data.get('case_narrative', {}).get('title', 'N/A')}")
    print(f"  Word count: {word_count}")
    print(f"  Testable elements identified: {testable_elements}")
    print(f"  Saved to: {output_file}")
    print(cost_tracker.get_summary())

    return output_data


def main():
    parser = argparse.ArgumentParser(description="Generate case study narratives for NEGP")
    parser.add_argument("--persona", required=True, help="Path to persona JSON file")
    parser.add_argument("--financial-profile", required=True, help="Path to financial profile JSON file")
    parser.add_argument("--output", help="Output JSON file path")
    parser.add_argument("--case-number", type=int, default=1, help="Case number for title")
    parser.add_argument("--model", default="claude-opus-4-5-20251101",
                        choices=["claude-sonnet-4-20250514", "claude-opus-4-5-20251101"],
                        help="Claude model to use (default: opus for quality)")

    args = parser.parse_args()

    # Check for existing lock file (prevent concurrent runs)
    if LockFile:
        output_file = Path(args.output) if args.output else Path(args.persona).parent / f"case_narrative_{args.case_number}.json"
        output_dir = output_file.parent
        lock = LockFile(
            lock_path=output_dir / f'.generate_case_narrative_case_{args.case_number}.lock',
            script_name='generate_case_narrative.py',
            context={'case_number': args.case_number, 'model': args.model}
        )
        
        if not lock.acquire():
            print("\n" + "=" * 70, file=sys.stderr)
            print("ERROR: Script is already running!", file=sys.stderr)
            print("=" * 70, file=sys.stderr)
            print(lock.error_message, file=sys.stderr)
            print("\nExiting to prevent duplicate API calls and costs.", file=sys.stderr)
            sys.exit(1)
        
        print(f"Lock file created: {lock.lock_path}")

    try:
        result = generate_case_narrative(
            persona_file=Path(args.persona),
            financial_profile_file=Path(args.financial_profile),
            output_file=Path(args.output) if args.output else None,
            case_number=args.case_number,
            model=args.model
        )

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
