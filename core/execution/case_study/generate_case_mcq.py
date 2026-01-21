#!/usr/bin/env python3
"""
Generate MCQ questions for NEGP case studies.
Creates 10 MCQ questions based on the case narrative and financial data.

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

    def __init__(self, model: str = "claude-opus-4-5-20251101"):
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
        pricing = self.PRICING.get(self.model, self.PRICING["claude-opus-4-5-20251101"])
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
  Input:  {self.input_tokens:,} tokens ({breakdown['input']})
  Output: {self.output_tokens:,} tokens ({breakdown['output']})
  Embeddings:  {self.embedding_tokens:,} tokens ({breakdown['embeddings']})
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


def validate_mcq_questions(questions: List[Dict], financial_profile: Dict) -> List[Dict]:
    """
    Validate MCQ questions for consistency with case data.

    Returns list of issues for each question.
    """
    validation_results = []

    for q in questions:
        issues = []
        q_id = q.get('id', 'unknown')

        # Check required fields
        required_fields = ['question', 'options', 'correct_answer', 'explanation']
        for field in required_fields:
            if not q.get(field):
                issues.append(f"Missing required field: {field}")

        # Check options structure
        options = q.get('options', {})
        if len(options) != 4:
            issues.append(f"Expected 4 options, got {len(options)}")

        expected_keys = ['A', 'B', 'C', 'D']
        for key in expected_keys:
            if key not in options:
                issues.append(f"Missing option {key}")

        # Check correct answer is valid
        correct = q.get('correct_answer', '')
        if correct not in expected_keys:
            issues.append(f"Invalid correct_answer: {correct}")

        # Check for empty options
        for key, value in options.items():
            if not value or len(str(value).strip()) < 2:
                issues.append(f"Option {key} is empty or too short")

        validation_results.append({
            "question_id": q_id,
            "valid": len(issues) == 0,
            "issues": issues
        })

    return validation_results


def generate_case_mcq(
    narrative_file: Path,
    financial_profile_file: Path,
    output_file: Optional[Path] = None,
    supabase_url: Optional[str] = None,
    supabase_key: Optional[str] = None,
    model: str = "claude-opus-4-5-20251101"  # Default to Opus for quality
) -> Dict:
    """
    Generate MCQ questions for a case study.

    Args:
        narrative_file: Path to narrative JSON file
        financial_profile_file: Path to financial profile JSON file
        output_file: Path to save output
        supabase_url: Supabase project URL
        supabase_key: Supabase service role key
        model: Claude model to use

    Returns:
        Dictionary with MCQ questions and metadata
    """
    cost_tracker = CostTracker(model=model)
    model_short = "Opus 4.5" if "opus" in model else "Sonnet 4"
    workspace_root = Path(__file__).parent.parent.parent.parent

    # Load inputs
    if not narrative_file.exists():
        raise FileNotFoundError(f"Narrative file not found: {narrative_file}")
    if not financial_profile_file.exists():
        raise FileNotFoundError(f"Financial profile file not found: {financial_profile_file}")

    with open(narrative_file, 'r', encoding='utf-8') as f:
        narrative_data = json.load(f)

    with open(financial_profile_file, 'r', encoding='utf-8') as f:
        financial_data = json.load(f)

    case_id = narrative_data.get('case_id', 'unknown')
    chapters = narrative_data.get('chapters', [])
    narrative = narrative_data.get('narrative', {})
    financial_profile = financial_data.get('financial_profile', {})

    # Get the full markdown narrative
    case_narrative = narrative.get('full_text_markdown', '')
    if not case_narrative:
        # Reconstruct from sections
        sections = narrative.get('case_narrative', {}).get('sections', [])
        case_narrative = "\n\n".join([s.get('content', '') for s in sections])

    print(f"\n{'='*60}")
    print(f"Generating MCQ Questions")
    print(f"{'='*60}")
    print(f"Case ID: {case_id}")
    print(f"Chapters: {chapters}")
    print(f"Target: 10 questions")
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

    # Query chapter context for regulatory/technical accuracy
    print("Retrieving chapter context from Supabase...")
    query_text = f"Règles fiscales, comptes enregistrés, mesure de rendement, planification pour les chapitres {chapters}"
    chapter_context = query_supabase_chapters(supabase, chapters, query_text, top_k=8)

    # Load prompt template
    prompt_path = workspace_root / "core/prompts/case_study/generate_case_mcq.txt"
    if not prompt_path.exists():
        raise FileNotFoundError(f"Prompt template not found: {prompt_path}")
    prompt_template = prompt_path.read_text(encoding='utf-8')

    # Format prompt
    prompt = prompt_template.format(
        case_narrative=case_narrative,
        financial_profile_json=json.dumps(financial_profile, indent=2, ensure_ascii=False),
        chapters=", ".join(map(str, chapters)),
        chapter_context=chapter_context
    )

    # Generate with Claude
    print(f"Generating MCQ questions with Claude {model_short}...")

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
        mcq_data = json.loads(response_text)
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON response: {e}", file=sys.stderr)
        print(f"Response text: {response_text[:1000]}...", file=sys.stderr)
        raise

    questions = mcq_data.get('questions', [])

    # Validate questions
    print("Validating MCQ questions...")
    validation_results = validate_mcq_questions(questions, financial_profile)

    valid_count = sum(1 for v in validation_results if v['valid'])
    print(f"  Valid questions: {valid_count}/{len(questions)}")

    for v in validation_results:
        if not v['valid']:
            print(f"  Warning: {v['question_id']} has issues: {v['issues']}")

    # Build output
    output_data = {
        "case_id": case_id,
        "generated_at": datetime.now().isoformat(),
        "model": model,
        "model_short": model_short,
        "chapters": chapters,
        "questions": questions,
        "distribution": mcq_data.get('distribution', {}),
        "difficulty_distribution": mcq_data.get('difficulty_distribution', {}),
        "validation": {
            "total_questions": len(questions),
            "valid_questions": valid_count,
            "results": validation_results
        },
        "source_files": {
            "narrative": str(narrative_file),
            "financial_profile": str(financial_profile_file)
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
        output_file = output_dir / f"mcq_{case_id}.json"

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(output_data, indent=2, ensure_ascii=False), encoding='utf-8')

    # Also export to markdown for review
    markdown_file = output_file.with_name(f"mcq_{case_id}.md")
    export_mcq_to_markdown(questions, case_id, markdown_file)

    # Summary
    distribution = mcq_data.get('distribution', {})
    print(f"\n[OK] MCQ questions generated successfully")
    print(f"  Total questions: {len(questions)}")
    print(f"  Distribution: {distribution}")
    print(f"  Saved to: {output_file}")
    print(f"  Markdown: {markdown_file}")
    print(cost_tracker.get_summary())

    return output_data


def export_mcq_to_markdown(questions: List[Dict], case_id: str, output_file: Path):
    """Export MCQ questions to markdown format for review."""
    lines = [
        f"# Questions MCQ - {case_id}",
        "",
        f"*Généré le {datetime.now().strftime('%Y-%m-%d %H:%M')}*",
        "",
        "---",
        ""
    ]

    for q in questions:
        q_id = q.get('id', '?')
        q_type = q.get('type', 'unknown')
        difficulty = q.get('difficulty', 'medium')
        question = q.get('question', '')
        options = q.get('options', {})
        correct = q.get('correct_answer', '')
        explanation = q.get('explanation', '')
        calc_steps = q.get('calculation_steps', '')
        chapters = q.get('chapter_reference', [])

        lines.append(f"## {q_id}. ({q_type.capitalize()}, {difficulty})")
        lines.append("")
        lines.append(question)
        lines.append("")

        for opt_key in ['A', 'B', 'C', 'D']:
            opt_value = options.get(opt_key, '')
            marker = "**" if opt_key == correct else ""
            lines.append(f"{marker}{opt_key}. {opt_value}{marker}")

        lines.append("")
        lines.append(f"**Réponse correcte:** {correct}")
        lines.append("")
        lines.append(f"**Explication:** {explanation}")

        if calc_steps:
            lines.append("")
            lines.append(f"**Calcul:** {calc_steps}")

        if chapters:
            lines.append("")
            lines.append(f"**Chapitres:** {', '.join(map(str, chapters))}")

        lines.append("")
        lines.append("---")
        lines.append("")

    output_file.write_text("\n".join(lines), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description="Generate MCQ questions for NEGP case studies")
    parser.add_argument("--narrative", required=True, help="Path to narrative JSON file")
    parser.add_argument("--financial-profile", required=True, help="Path to financial profile JSON file")
    parser.add_argument("--output", help="Output JSON file path")
    parser.add_argument("--supabase-url", help="Supabase URL (or set SUPABASE_URL env var)")
    parser.add_argument("--supabase-key", help="Supabase key (or set SUPABASE_KEY env var)")
    parser.add_argument("--model", default="claude-opus-4-5-20251101",
                        choices=["claude-sonnet-4-20250514", "claude-opus-4-5-20251101"],
                        help="Claude model to use (default: opus for quality)")

    args = parser.parse_args()

    try:
        result = generate_case_mcq(
            narrative_file=Path(args.narrative),
            financial_profile_file=Path(args.financial_profile),
            output_file=Path(args.output) if args.output else None,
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
