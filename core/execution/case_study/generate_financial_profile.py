#!/usr/bin/env python3
"""
Generate financial profiles for NEGP case studies.
Takes a persona as input and generates detailed financial data using Claude Opus 4.5.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

try:
    from supabase import create_client, Client
except ImportError:
    print("Error: supabase-py not installed. Install with: pip install supabase", file=sys.stderr)
    sys.exit(1)

try:
    import anthropic
except ImportError:
    print("Error: anthropic not installed. Install with: pip install anthropic", file=sys.stderr)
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


class CostTracker:
    """Track API costs for Claude models."""

    PRICING = {
        "claude-opus-4-5-20251101": {"input": 15.00, "output": 75.00},
        "claude-sonnet-4-20250514": {"input": 3.00, "output": 15.00},
    }
    EMBEDDING_PRICE = 0.02

    def __init__(self, model: str = "claude-sonnet-4-20250514"):
        self.model = model
        self.input_tokens = 0
        self.output_tokens = 0
        self.embedding_tokens = 0

    def add_usage(self, input_tokens: int, output_tokens: int):
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens

    def add_embedding_usage(self, tokens: int):
        self.embedding_tokens += tokens

    def get_breakdown(self) -> Dict:
        pricing = self.PRICING.get(self.model, self.PRICING["claude-sonnet-4-20250514"])
        input_cost = (self.input_tokens / 1_000_000) * pricing["input"]
        output_cost = (self.output_tokens / 1_000_000) * pricing["output"]
        embedding_cost = (self.embedding_tokens / 1_000_000) * self.EMBEDDING_PRICE
        return {
            "model": self.model,
            "input": f"${input_cost:.4f}",
            "output": f"${output_cost:.4f}",
            "embeddings": f"${embedding_cost:.4f}",
            "total": f"${input_cost + output_cost + embedding_cost:.4f}"
        }

    def get_summary(self) -> str:
        breakdown = self.get_breakdown()
        model_short = "Opus" if "opus" in self.model else "Sonnet"
        return f"""
Cost Summary ({model_short}):
  Input:      {self.input_tokens:,} tokens ({breakdown['input']})
  Output:     {self.output_tokens:,} tokens ({breakdown['output']})
  Embeddings: {self.embedding_tokens:,} tokens ({breakdown['embeddings']})
  Total: {breakdown['total']}
"""


def query_supabase_chapters(
    supabase: Client,
    chapters: List[int],
    query_text: str,
    top_k: int = 5
) -> str:
    """Query Supabase for relevant chunks from specified chapters."""
    import numpy as np

    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        raise ValueError("OPENAI_API_KEY not set")

    openai_client = OpenAI(api_key=openai_key)
    response = openai_client.embeddings.create(
        model="text-embedding-3-small",
        input=query_text
    )
    query_embedding = response.data[0].embedding

    all_chunks = []

    for chapter_num in chapters:
        # Query chunks for this chapter (chapters are stored as module_num in NEGP)
        result = supabase.table("chunks").select("*").eq("course", "negp").eq("module_num", chapter_num).execute()

        if not result.data:
            result = supabase.table("chunks").select("*").eq("course", "NEGP").eq("module_num", chapter_num).execute()

        if not result.data:
            continue

        query_vec = np.array(query_embedding, dtype=np.float32)
        chunks_with_similarity = []

        for chunk in result.data:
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
        for _, chunk in chunks_with_similarity[:top_k]:
            chunk['chapter_num'] = chapter_num
            all_chunks.append(chunk)

    if not all_chunks:
        return "Aucun contexte de chapitre disponible."

    return "\n\n".join([
        f"[Chapitre {chunk.get('chapter_num', '?')}]\n{chunk.get('chunk_text', '')[:1500]}"
        for chunk in all_chunks
    ])


def validate_financial_profile(profile: Dict) -> List[str]:
    """
    Validate internal consistency of financial profile.

    Returns list of issues found (empty if valid).
    """
    issues = []

    # Check portfolio allocations sum to ~100%
    strategic = profile.get('portfolio', {}).get('strategic_allocation', {})
    if strategic:
        total = sum(strategic.values())
        if abs(total - 1.0) > 0.02:  # Allow 2% tolerance
            issues.append(f"Strategic allocation sums to {total*100:.1f}%, should be ~100%")

    tactical = profile.get('portfolio', {}).get('tactical_allocation', {})
    if tactical:
        total = sum(tactical.values())
        if abs(total - 1.0) > 0.02:
            issues.append(f"Tactical allocation sums to {total*100:.1f}%, should be ~100%")

    # Check net worth calculation
    net_worth_summary = profile.get('net_worth_summary', {})
    if net_worth_summary:
        calculated_net = net_worth_summary.get('total_assets', 0) - net_worth_summary.get('total_liabilities', 0)
        reported_net = net_worth_summary.get('net_worth', 0)
        if abs(calculated_net - reported_net) > 1000:  # Allow $1000 rounding
            issues.append(f"Net worth inconsistent: assets - liabilities = ${calculated_net:,.0f} but reported ${reported_net:,.0f}")

    # Check account holdings sum to account balance
    for account in profile.get('portfolio', {}).get('accounts', []):
        holdings_total = sum(h.get('value', 0) for h in account.get('holdings', []))
        balance = account.get('balance', 0)
        if abs(holdings_total - balance) > 100:  # Allow $100 rounding
            issues.append(f"Account '{account.get('type')}' holdings ({holdings_total:,.0f}) don't match balance ({balance:,.0f})")

    # Check percentages in holdings
    for account in profile.get('portfolio', {}).get('accounts', []):
        pct_total = sum(h.get('percentage', 0) for h in account.get('holdings', []))
        if account.get('holdings') and abs(pct_total - 100) > 2:
            issues.append(f"Account '{account.get('type')}' holdings percentages sum to {pct_total:.1f}%, should be ~100%")

    # Check realistic beta values
    for fund in profile.get('fund_performance_data', []):
        beta = fund.get('beta_3y', 1.0)
        if beta < 0 or beta > 2.5:
            issues.append(f"Fund '{fund.get('fund_name')}' has unrealistic beta: {beta}")

    # Check R² values
    for fund in profile.get('fund_performance_data', []):
        r2 = fund.get('r_squared', 0)
        if r2 < 0 or r2 > 1:
            issues.append(f"Fund '{fund.get('fund_name')}' has invalid R²: {r2}")

    return issues


def generate_financial_profile(
    persona_file: Path,
    output_file: Optional[Path] = None,
    supabase_url: Optional[str] = None,
    supabase_key: Optional[str] = None,
    model: str = "claude-sonnet-4-20250514"  # Default to Sonnet for cost efficiency
) -> Dict:
    """
    Generate a financial profile for an existing persona.

    Args:
        persona_file: Path to persona JSON file
        output_file: Path to save output JSON
        supabase_url: Supabase project URL
        supabase_key: Supabase service role key
        model: Claude model to use

    Returns:
        Dictionary with financial profile and metadata
    """
    cost_tracker = CostTracker(model=model)
    model_short = "Opus 4.5" if "opus" in model else "Sonnet 4"
    workspace_root = Path(__file__).parent.parent.parent.parent

    # Load persona
    if not persona_file.exists():
        raise FileNotFoundError(f"Persona file not found: {persona_file}")

    with open(persona_file, 'r', encoding='utf-8') as f:
        persona_data = json.load(f)

    case_id = persona_data.get('case_id', 'unknown')
    chapters = persona_data.get('theme', {}).get('chapters', [])
    persona = persona_data.get('persona', {})

    print(f"\n{'='*60}")
    print(f"Generating Financial Profile")
    print(f"{'='*60}")
    print(f"Case ID: {case_id}")
    print(f"Chapters: {chapters}")
    print(f"Model: Claude {model_short}")
    print()

    # Initialize clients
    supabase_url = supabase_url or os.getenv("SUPABASE_URL")
    supabase_key = supabase_key or os.getenv("SUPABASE_KEY")

    if not supabase_url or not supabase_key:
        raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set")

    supabase: Client = create_client(supabase_url, supabase_key)

    anthropic_key = os.getenv("CLAUDE_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    if not anthropic_key:
        raise ValueError("CLAUDE_API_KEY or ANTHROPIC_API_KEY must be set")

    anthropic_client = anthropic.Anthropic(api_key=anthropic_key)

    # Query chapter context
    print("Retrieving chapter context from Supabase...")
    query_text = f"Concepts de planification financière, portefeuille, et fiscalité pour les chapitres {chapters}"
    chapter_context = query_supabase_chapters(supabase, chapters, query_text, top_k=5)

    # Load prompt template
    prompt_path = workspace_root / "core/prompts/case_study/generate_financial_profile.txt"
    if not prompt_path.exists():
        raise FileNotFoundError(f"Prompt template not found: {prompt_path}")
    prompt_template = prompt_path.read_text(encoding='utf-8')

    # Format prompt
    prompt = prompt_template.format(
        persona_json=json.dumps(persona, indent=2, ensure_ascii=False),
        chapters=", ".join(map(str, chapters)),
        chapter_context=chapter_context
    )

    # Generate with Claude
    print(f"Generating financial profile with Claude {model_short}...")

    message = anthropic_client.messages.create(
        model=model,
        max_tokens=8192,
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

    try:
        financial_profile = json.loads(response_text)
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON response: {e}", file=sys.stderr)
        print(f"Response text: {response_text[:1000]}...", file=sys.stderr)
        raise

    # Validate profile
    print("Validating financial profile consistency...")
    issues = validate_financial_profile(financial_profile)

    if issues:
        print(f"  Warning: {len(issues)} consistency issues found:")
        for issue in issues:
            print(f"    - {issue}")
    else:
        print("  [OK] All consistency checks passed")

    # Build output
    output_data = {
        "case_id": case_id,
        "generated_at": datetime.now().isoformat(),
        "model": model,
        "model_short": model_short,
        "persona_file": str(persona_file),
        "chapters": chapters,
        "financial_profile": financial_profile,
        "validation": {
            "passed": len(issues) == 0,
            "issues": issues
        },
        "cost": cost_tracker.get_breakdown(),
        "usage": {
            "input_tokens": cost_tracker.input_tokens,
            "output_tokens": cost_tracker.output_tokens,
            "embedding_tokens": cost_tracker.embedding_tokens
        }
    }

    # Save output
    if output_file is None:
        output_dir = workspace_root / "courses/negp/output/case_study"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_file = output_dir / f"financial_profile_{case_id}.json"

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(output_data, indent=2, ensure_ascii=False), encoding='utf-8')

    # Summary
    net_worth = financial_profile.get('net_worth_summary', {}).get('net_worth', 0)
    total_investments = financial_profile.get('portfolio', {}).get('total_investable_assets', 0)
    num_recommendations = len(financial_profile.get('advisor_recommendations', []))

    print(f"\n[OK] Financial profile generated successfully")
    print(f"  Net Worth: ${net_worth:,.0f}")
    print(f"  Investable Assets: ${total_investments:,.0f}")
    print(f"  Advisor Recommendations: {num_recommendations}")
    print(f"  Saved to: {output_file}")
    print(cost_tracker.get_summary())

    return output_data


def main():
    parser = argparse.ArgumentParser(description="Generate financial profiles for NEGP case studies")
    parser.add_argument("--persona", required=True, help="Path to persona JSON file")
    parser.add_argument("--output", help="Output JSON file path")
    parser.add_argument("--supabase-url", help="Supabase URL (or set SUPABASE_URL env var)")
    parser.add_argument("--supabase-key", help="Supabase key (or set SUPABASE_KEY env var)")
    parser.add_argument("--model", default="claude-sonnet-4-20250514",
                        choices=["claude-sonnet-4-20250514", "claude-opus-4-5-20251101"],
                        help="Claude model to use (default: sonnet for cost efficiency)")

    args = parser.parse_args()

    try:
        persona_file = Path(args.persona)
        output_file = Path(args.output) if args.output else None

        result = generate_financial_profile(
            persona_file=persona_file,
            output_file=output_file,
            supabase_url=args.supabase_url,
            supabase_key=args.supabase_key,
            model=args.model
        )

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
