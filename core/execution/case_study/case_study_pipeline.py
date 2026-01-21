#!/usr/bin/env python3
"""
Complete pipeline for NEGP case study generation.
Orchestrates: Persona -> Financial Profile -> Narrative -> MCQ

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

# Try to load dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Import pipeline stages
from generate_case_persona import generate_case_persona
from generate_financial_profile import generate_financial_profile
from generate_case_narrative import generate_case_narrative
from generate_case_mcq import generate_case_mcq


class PipelineCostTracker:
    """Aggregate costs across all pipeline stages."""

    # Model pricing
    PRICING = {
        "claude-opus-4-5-20251101": {"input": 15.00, "output": 75.00},
        "claude-sonnet-4-20250514": {"input": 3.00, "output": 15.00},
    }
    EMBEDDING_PRICE = 0.02

    def __init__(self):
        self.stage_costs = {}
        self.stage_models = {}
        self.total_input = 0
        self.total_output = 0
        self.total_embedding = 0
        self.total_cost = 0.0

    def add_stage(self, stage_name: str, cost_data: Dict, usage_data: Dict):
        """Add costs from a pipeline stage."""
        self.stage_costs[stage_name] = cost_data
        self.stage_models[stage_name] = cost_data.get('model', 'unknown')

        self.total_input += usage_data.get('input_tokens', 0)
        self.total_output += usage_data.get('output_tokens', 0)
        self.total_embedding += usage_data.get('embedding_tokens', 0)

        # Parse and accumulate total cost
        total_str = cost_data.get('total', '$0')
        try:
            self.total_cost += float(total_str.replace('$', ''))
        except:
            pass

    def get_summary(self) -> str:
        """Get formatted cost summary across all stages."""
        lines = [
            "",
            "=" * 60,
            "PIPELINE COST SUMMARY (Hybrid Strategy)",
            "=" * 60,
            "",
            "Stage Breakdown:",
        ]

        for stage, costs in self.stage_costs.items():
            model = self.stage_models.get(stage, 'unknown')
            model_short = "Sonnet" if "sonnet" in model else "Opus"
            lines.append(f"  {stage} [{model_short}]: {costs.get('total', 'N/A')}")

        lines.extend([
            "",
            "Token Usage:",
            f"  Total Input:  {self.total_input:,} tokens",
            f"  Total Output: {self.total_output:,} tokens",
            f"  Embeddings:   {self.total_embedding:,} tokens",
            "",
            f"TOTAL COST: ${self.total_cost:.4f}",
            "=" * 60,
        ])

        return "\n".join(lines)


def run_pipeline(
    theme_name: Optional[str] = None,
    client_type: Optional[str] = None,
    case_number: int = 1,
    output_dir: Optional[Path] = None,
    skip_stages: Optional[list] = None,
    model_strategy: str = "hybrid"  # "hybrid", "opus", or "sonnet"
) -> Dict:
    """
    Run the complete case study generation pipeline.

    Args:
        theme_name: Optional theme to use
        client_type: Optional client type override
        case_number: Case number for naming
        output_dir: Output directory
        skip_stages: List of stages to skip (for resuming)
        model_strategy: Model strategy - "hybrid" (Sonnet for 1-2, Opus for 3-4),
                       "opus" (Opus for all), or "sonnet" (Sonnet for all)

    Returns:
        Dictionary with all generated data and costs
    """
    skip_stages = skip_stages or []
    cost_tracker = PipelineCostTracker()

    # Define models based on strategy
    SONNET = "claude-sonnet-4-20250514"
    OPUS = "claude-opus-4-5-20251101"

    if model_strategy == "hybrid":
        # Sonnet for data generation, Opus for quality content
        model_persona = SONNET
        model_financial = SONNET
        model_narrative = OPUS
        model_mcq = OPUS
        strategy_desc = "Hybrid (Sonnet for stages 1-2, Opus for stages 3-4)"
    elif model_strategy == "opus":
        model_persona = OPUS
        model_financial = OPUS
        model_narrative = OPUS
        model_mcq = OPUS
        strategy_desc = "Full Opus 4.5 (all stages)"
    else:  # sonnet
        model_persona = SONNET
        model_financial = SONNET
        model_narrative = SONNET
        model_mcq = SONNET
        strategy_desc = "Full Sonnet 4 (all stages)"

    workspace_root = Path(__file__).parent.parent.parent.parent

    if output_dir is None:
        output_dir = workspace_root / "courses/negp/output/case_study"
    output_dir.mkdir(parents=True, exist_ok=True)

    # Generate timestamp for this run
    run_timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    run_dir = output_dir / f"case_{run_timestamp}"
    run_dir.mkdir(parents=True, exist_ok=True)

    print("\n" + "=" * 70)
    print("NEGP CASE STUDY GENERATION PIPELINE")
    print("=" * 70)
    print(f"Theme: {theme_name or 'Random'}")
    print(f"Client Type: {client_type or 'Auto-selected'}")
    print(f"Case Number: {case_number}")
    print(f"Output Directory: {run_dir}")
    print(f"Model Strategy: {strategy_desc}")
    print("=" * 70)

    results = {
        "run_id": run_timestamp,
        "stages": {},
        "files": {}
    }

    # =========================================================================
    # STAGE 1: Generate Persona
    # =========================================================================
    if "persona" not in skip_stages:
        print("\n" + "-" * 60)
        print("STAGE 1: Generating Client Persona")
        print("-" * 60)

        persona_output = run_dir / "01_persona.json"

        try:
            persona_result = generate_case_persona(
                theme_name=theme_name,
                client_type_override=client_type,
                output_file=persona_output,
                model=model_persona
            )

            results["stages"]["persona"] = "success"
            results["files"]["persona"] = str(persona_output)
            results["case_id"] = persona_result.get("case_id")

            cost_tracker.add_stage(
                "1. Persona",
                persona_result.get("cost", {}),
                persona_result.get("usage", {})
            )

            # Extract info for display
            persona = persona_result.get("persona", {}).get("persona", {})
            primary = persona.get("primary_client", {})
            print(f"\n  [OK] Persona created: {primary.get('first_name', 'N/A')} {primary.get('last_name', 'N/A')}")

        except Exception as e:
            print(f"\n  [ERROR] Persona generation failed: {e}")
            results["stages"]["persona"] = f"failed: {e}"
            raise
    else:
        print("\n[SKIP] Stage 1: Persona (using existing)")
        # Look for existing persona file
        existing = list(run_dir.glob("*persona*.json"))
        if existing:
            persona_output = existing[0]
            results["files"]["persona"] = str(persona_output)

    # =========================================================================
    # STAGE 2: Generate Financial Profile
    # =========================================================================
    if "financial" not in skip_stages:
        print("\n" + "-" * 60)
        print("STAGE 2: Generating Financial Profile")
        print("-" * 60)

        financial_output = run_dir / "02_financial_profile.json"

        try:
            financial_result = generate_financial_profile(
                persona_file=Path(results["files"]["persona"]),
                output_file=financial_output,
                model=model_financial
            )

            results["stages"]["financial"] = "success"
            results["files"]["financial_profile"] = str(financial_output)

            cost_tracker.add_stage(
                "2. Financial Profile",
                financial_result.get("cost", {}),
                financial_result.get("usage", {})
            )

            # Extract info for display
            profile = financial_result.get("financial_profile", {})
            net_worth = profile.get("net_worth_summary", {}).get("net_worth", 0)
            print(f"\n  [OK] Financial profile created: Net worth ${net_worth:,.0f}")

        except Exception as e:
            print(f"\n  [ERROR] Financial profile generation failed: {e}")
            results["stages"]["financial"] = f"failed: {e}"
            raise
    else:
        print("\n[SKIP] Stage 2: Financial Profile (using existing)")
        existing = list(run_dir.glob("*financial*.json"))
        if existing:
            financial_output = existing[0]
            results["files"]["financial_profile"] = str(financial_output)

    # =========================================================================
    # STAGE 3: Generate Case Narrative
    # =========================================================================
    if "narrative" not in skip_stages:
        print("\n" + "-" * 60)
        print("STAGE 3: Generating Case Narrative")
        print("-" * 60)

        narrative_output = run_dir / "03_narrative.json"

        try:
            narrative_result = generate_case_narrative(
                persona_file=Path(results["files"]["persona"]),
                financial_profile_file=Path(results["files"]["financial_profile"]),
                output_file=narrative_output,
                case_number=case_number,
                model=model_narrative
            )

            results["stages"]["narrative"] = "success"
            results["files"]["narrative"] = str(narrative_output)
            results["files"]["narrative_md"] = str(narrative_output.with_suffix('.md'))

            cost_tracker.add_stage(
                "3. Narrative",
                narrative_result.get("cost", {}),
                narrative_result.get("usage", {})
            )

            # Extract info for display
            narrative = narrative_result.get("narrative", {})
            title = narrative.get("case_narrative", {}).get("title", "N/A")
            word_count = narrative.get("word_count", 0)
            print(f"\n  [OK] Narrative created: {title}")
            print(f"       Word count: {word_count}")

        except Exception as e:
            print(f"\n  [ERROR] Narrative generation failed: {e}")
            results["stages"]["narrative"] = f"failed: {e}"
            raise
    else:
        print("\n[SKIP] Stage 3: Narrative (using existing)")
        existing = list(run_dir.glob("*narrative*.json"))
        if existing:
            narrative_output = existing[0]
            results["files"]["narrative"] = str(narrative_output)

    # =========================================================================
    # STAGE 4: Generate MCQ Questions
    # =========================================================================
    if "mcq" not in skip_stages:
        print("\n" + "-" * 60)
        print("STAGE 4: Generating MCQ Questions")
        print("-" * 60)

        mcq_output = run_dir / "04_mcq.json"

        try:
            mcq_result = generate_case_mcq(
                narrative_file=Path(results["files"]["narrative"]),
                financial_profile_file=Path(results["files"]["financial_profile"]),
                output_file=mcq_output,
                model=model_mcq
            )

            results["stages"]["mcq"] = "success"
            results["files"]["mcq"] = str(mcq_output)
            results["files"]["mcq_md"] = str(mcq_output.with_name(f"mcq_{results.get('case_id', 'unknown')}.md"))

            cost_tracker.add_stage(
                "4. MCQ",
                mcq_result.get("cost", {}),
                mcq_result.get("usage", {})
            )

            # Extract info for display
            questions = mcq_result.get("questions", [])
            distribution = mcq_result.get("distribution", {})
            print(f"\n  [OK] MCQ questions created: {len(questions)} questions")
            print(f"       Distribution: {distribution}")

        except Exception as e:
            print(f"\n  [ERROR] MCQ generation failed: {e}")
            results["stages"]["mcq"] = f"failed: {e}"
            raise
    else:
        print("\n[SKIP] Stage 4: MCQ (using existing)")

    # =========================================================================
    # FINAL SUMMARY
    # =========================================================================
    print(cost_tracker.get_summary())

    # Save pipeline results
    results["total_cost"] = {
        "input_tokens": cost_tracker.total_input,
        "output_tokens": cost_tracker.total_output,
        "embedding_tokens": cost_tracker.total_embedding
    }
    results["completed_at"] = datetime.now().isoformat()

    results_file = run_dir / "pipeline_results.json"
    results_file.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding='utf-8')

    print("\n" + "=" * 70)
    print("PIPELINE COMPLETE")
    print("=" * 70)
    print(f"Case ID: {results.get('case_id', 'N/A')}")
    print(f"Output Directory: {run_dir}")
    print(f"Files generated:")
    for file_type, file_path in results.get("files", {}).items():
        print(f"  - {file_type}: {Path(file_path).name}")
    print("=" * 70)

    return results


def main():
    parser = argparse.ArgumentParser(
        description="Generate complete NEGP case studies with MCQ questions",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Generate a random case study
  python case_study_pipeline.py

  # Generate with specific theme
  python case_study_pipeline.py --theme fiscalite_comptes_enregistres

  # Generate with specific client type
  python case_study_pipeline.py --client-type entrepreneur

  # List available themes
  python case_study_pipeline.py --list-themes

  # Resume from a specific stage
  python case_study_pipeline.py --skip persona,financial
        """
    )
    parser.add_argument("--theme", help="Theme name to use")
    parser.add_argument("--client-type", help="Client type to generate")
    parser.add_argument("--case-number", type=int, default=1, help="Case number")
    parser.add_argument("--output-dir", help="Output directory")
    parser.add_argument("--skip", help="Comma-separated stages to skip: persona,financial,narrative,mcq")
    parser.add_argument("--list-themes", action="store_true", help="List available themes")
    parser.add_argument("--model-strategy", default="hybrid",
                        choices=["hybrid", "opus", "sonnet"],
                        help="Model strategy: hybrid (Sonnet for 1-2, Opus for 3-4), opus (all Opus), or sonnet (all Sonnet)")

    args = parser.parse_args()

    # Handle list themes
    if args.list_themes:
        import yaml
        workspace_root = Path(__file__).parent.parent.parent.parent
        config_path = workspace_root / "courses/negp/config/case_study_config.yaml"
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        print("\nAvailable themes:")
        for theme in config.get('chapter_themes', []):
            print(f"\n  {theme['name']}:")
            print(f"    Description: {theme['description']}")
            print(f"    Chapters: {theme['chapters']}")
            print(f"    Client types: {', '.join(theme['client_types'])}")
        print()
        return

    # Parse skip stages
    skip_stages = []
    if args.skip:
        skip_stages = [s.strip() for s in args.skip.split(',')]

    try:
        output_dir = Path(args.output_dir) if args.output_dir else None

        results = run_pipeline(
            theme_name=args.theme,
            client_type=args.client_type,
            case_number=args.case_number,
            output_dir=output_dir,
            skip_stages=skip_stages,
            model_strategy=args.model_strategy
        )

        print("\n[SUCCESS] Case study generation complete!")

    except Exception as e:
        print(f"\n[FAILED] Pipeline error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
