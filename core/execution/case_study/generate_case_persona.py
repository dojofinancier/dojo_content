#!/usr/bin/env python3
"""
Generate client personas for NEGP case studies.
Uses Supabase for semantic search of chapter content and Claude Opus 4.5 for generation.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import random
import sys
import yaml
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Tuple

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

    # Claude pricing (per 1M tokens)
    PRICING = {
        "claude-opus-4-5-20251101": {"input": 15.00, "output": 75.00},
        "claude-sonnet-4-20250514": {"input": 3.00, "output": 15.00},
        "claude-sonnet-4-20250514": {"input": 3.00, "output": 15.00},
    }
    EMBEDDING_PRICE = 0.02  # text-embedding-3-small per 1M tokens

    def __init__(self, model: str = "claude-opus-4-5-20251101"):
        self.model = model
        self.input_tokens = 0
        self.output_tokens = 0
        self.embedding_tokens = 0

    def add_usage(self, input_tokens: int, output_tokens: int):
        """Add Claude usage."""
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens

    def add_embedding_usage(self, tokens: int):
        """Add embedding usage."""
        self.embedding_tokens += tokens

    def get_breakdown(self) -> Dict:
        """Get cost breakdown."""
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
        """Get formatted cost summary."""
        breakdown = self.get_breakdown()
        model_short = "Opus" if "opus" in self.model else "Sonnet"
        return f"""
Cost Summary ({model_short}):
  Input:      {self.input_tokens:,} tokens ({breakdown['input']})
  Output:     {self.output_tokens:,} tokens ({breakdown['output']})
  Embeddings: {self.embedding_tokens:,} tokens ({breakdown['embeddings']})
  Total: {breakdown['total']}
"""


def load_config(config_path: Path) -> Dict:
    """Load case study configuration from YAML."""
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def query_supabase_chapters(
    supabase: Client,
    chapters: List[int],
    query_text: str,
    top_k: int = 10
) -> List[Dict]:
    """
    Query Supabase for relevant chunks from specified chapters.

    Args:
        supabase: Supabase client
        chapters: List of chapter numbers to search
        query_text: Query text for semantic search
        top_k: Number of chunks to retrieve per chapter

    Returns:
        List of chunk dictionaries with text and metadata
    """
    import numpy as np

    # Generate embedding for query using OpenAI
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        raise ValueError("OPENAI_API_KEY not set (needed for embeddings)")

    openai_client = OpenAI(api_key=openai_key)
    response = openai_client.embeddings.create(
        model="text-embedding-3-small",
        input=query_text
    )
    query_embedding = response.data[0].embedding

    all_chunks = []

    for chapter_num in chapters:
        # Query chunks for this chapter (chapters are stored as module_num in NEGP)
        # Try both 'negp' and 'NEGP' as course names
        result = supabase.table("chunks").select("*").eq("course", "negp").eq("module_num", chapter_num).execute()

        if not result.data:
            # Try with uppercase
            result = supabase.table("chunks").select("*").eq("course", "NEGP").eq("module_num", chapter_num).execute()

        if not result.data:
            print(f"  Warning: No chunks found for chapter {chapter_num}", file=sys.stderr)
            continue

        # Calculate cosine similarity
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

        # Sort and take top_k per chapter
        chunks_with_similarity.sort(reverse=True, key=lambda x: x[0])
        for _, chunk in chunks_with_similarity[:top_k]:
            chunk['chapter_num'] = chapter_num
            all_chunks.append(chunk)

    return all_chunks


def select_chapter_theme(config: Dict, theme_name: Optional[str] = None) -> Tuple[Dict, str]:
    """
    Select a chapter theme configuration.

    Args:
        config: Full configuration dictionary
        theme_name: Optional specific theme to use, otherwise random

    Returns:
        Tuple of (theme configuration, selected client type)
    """
    themes = config.get('chapter_themes', [])

    if not themes:
        raise ValueError("No chapter themes defined in configuration")

    if theme_name:
        # Find specific theme
        theme = next((t for t in themes if t['name'] == theme_name), None)
        if not theme:
            available = [t['name'] for t in themes]
            raise ValueError(f"Theme '{theme_name}' not found. Available: {available}")
    else:
        # Random selection
        theme = random.choice(themes)

    # Select a client type appropriate for this theme
    client_types = theme.get('client_types', ['family'])
    selected_client_type = random.choice(client_types)

    return theme, selected_client_type


def get_client_type_params(config: Dict, client_type: str) -> Dict:
    """Get parameters for a client type."""
    client_types = config.get('client_types', {})

    if client_type not in client_types:
        raise ValueError(f"Client type '{client_type}' not found in configuration")

    return client_types[client_type]


def generate_persona(
    chapters: List[int],
    chapter_context: str,
    client_type: str,
    client_params: Dict,
    prompt_template: str,
    anthropic_client: anthropic.Anthropic,
    model: str,
    cost_tracker: CostTracker,
    max_tokens: int = 8192
) -> Dict:
    """
    Generate a client persona using Claude Opus 4.5.

    Args:
        chapters: List of chapter numbers
        chapter_context: Combined context from chapters
        client_type: Type of client to generate
        client_params: Parameters for this client type
        prompt_template: Prompt template for generation
        anthropic_client: Anthropic API client
        model: Model to use
        cost_tracker: Cost tracking instance

    Returns:
        Generated persona dictionary
    """
    # Format prompt with parameters
    prompt = prompt_template.format(
        chapters=", ".join(map(str, chapters)),
        chapter_context=chapter_context,
        client_type=client_type,
        client_type_description=client_params.get('description', client_type),
        age_range=f"{client_params['age_range'][0]} à {client_params['age_range'][1]} ans",
        income_range=f"{client_params['income_range'][0]:,}$ à {client_params['income_range'][1]:,}$",
        net_worth_range=f"{client_params['net_worth_range'][0]:,}$ à {client_params['net_worth_range'][1]:,}$",
        typical_objectives="\n".join(f"- {obj}" for obj in client_params.get('typical_objectives', [])),
        family_situations="\n".join(f"- {sit}" for sit in client_params.get('family_situations', []))
    )

    # Call Claude API
    message = anthropic_client.messages.create(
        model=model,
        max_tokens=max_tokens,
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ]
    )

    # Track costs
    cost_tracker.add_usage(
        message.usage.input_tokens,
        message.usage.output_tokens
    )

    # Parse JSON response
    response_text = message.content[0].text

    # Extract JSON from response (handle potential markdown code blocks)
    if "```json" in response_text:
        json_start = response_text.find("```json") + 7
        json_end = response_text.find("```", json_start)
        response_text = response_text[json_start:json_end].strip()
    elif "```" in response_text:
        json_start = response_text.find("```") + 3
        json_end = response_text.find("```", json_start)
        response_text = response_text[json_start:json_end].strip()

    try:
        persona = json.loads(response_text)
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON response: {e}", file=sys.stderr)
        print(f"Response text: {response_text[:500]}...", file=sys.stderr)
        raise

    return persona


def generate_case_persona(
    theme_name: Optional[str] = None,
    client_type_override: Optional[str] = None,
    config_path: Optional[Path] = None,
    output_file: Optional[Path] = None,
    supabase_url: Optional[str] = None,
    supabase_key: Optional[str] = None,
    model: str = "claude-sonnet-4-20250514"  # Default to Sonnet for cost efficiency
) -> Dict:
    """
    Generate a complete client persona for a case study.

    Args:
        theme_name: Optional theme name to use
        client_type_override: Optional client type to force
        config_path: Path to configuration file
        output_file: Path to save output JSON
        supabase_url: Supabase project URL
        supabase_key: Supabase service role key
        model: Claude model to use

    Returns:
        Dictionary with persona and metadata
    """
    # Initialize cost tracker
    cost_tracker = CostTracker(model=model)

    # Get workspace root
    workspace_root = Path(__file__).parent.parent.parent.parent

    # Load configuration
    if config_path is None:
        config_path = workspace_root / "courses/negp/config/case_study_config.yaml"
    config = load_config(config_path)

    # Select theme and client type
    theme, selected_client_type = select_chapter_theme(config, theme_name)

    # Allow override of client type
    if client_type_override:
        selected_client_type = client_type_override

    client_params = get_client_type_params(config, selected_client_type)

    chapters = theme['chapters']

    model_short = "Opus 4.5" if "opus" in model else "Sonnet 4"
    print(f"\n{'='*60}")
    print(f"Generating NEGP Case Study Persona")
    print(f"{'='*60}")
    print(f"Theme: {theme['name']} - {theme['description']}")
    print(f"Chapters: {chapters}")
    print(f"Client Type: {selected_client_type}")
    print(f"Model: Claude {model_short}")
    print()

    # Initialize Supabase client
    supabase_url = supabase_url or os.getenv("SUPABASE_URL")
    supabase_key = supabase_key or os.getenv("SUPABASE_KEY")

    if not supabase_url or not supabase_key:
        raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set")

    supabase: Client = create_client(supabase_url, supabase_key)

    # Initialize Anthropic client
    anthropic_key = os.getenv("CLAUDE_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    if not anthropic_key:
        raise ValueError("CLAUDE_API_KEY or ANTHROPIC_API_KEY must be set")

    anthropic_client = anthropic.Anthropic(api_key=anthropic_key)

    # Query Supabase for chapter content
    print("Retrieving chapter context from Supabase...")
    query_text = f"Concepts clés pour {theme['description']} dans le cours NEGP"
    chunks = query_supabase_chapters(supabase, chapters, query_text, top_k=5)

    if not chunks:
        print("Warning: No chunks retrieved from Supabase. Proceeding without context.", file=sys.stderr)
        chapter_context = "Aucun contexte de chapitre disponible."
    else:
        print(f"  Retrieved {len(chunks)} chunks from chapters {chapters}")
        # Combine chunks into context
        chapter_context = "\n\n".join([
            f"[Chapitre {chunk.get('chapter_num', '?')}]\n{chunk.get('chunk_text', '')[:2000]}"
            for chunk in chunks
        ])

    # Load prompt template
    prompt_path = workspace_root / "core/prompts/case_study/generate_persona.txt"
    if not prompt_path.exists():
        raise FileNotFoundError(f"Prompt template not found: {prompt_path}")
    prompt_template = prompt_path.read_text(encoding='utf-8')

    # Generate persona
    print(f"Generating persona with Claude {model_short}...")

    persona = generate_persona(
        chapters=chapters,
        chapter_context=chapter_context,
        client_type=selected_client_type,
        client_params=client_params,
        prompt_template=prompt_template,
        anthropic_client=anthropic_client,
        model=model,
        cost_tracker=cost_tracker
    )

    # Build output structure
    output_data = {
        "case_id": f"negp_cas_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
        "generated_at": datetime.now().isoformat(),
        "model": model,
        "model_short": model_short,
        "theme": {
            "name": theme['name'],
            "description": theme['description'],
            "chapters": chapters
        },
        "client_type": selected_client_type,
        "persona": persona,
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
        output_file = output_dir / f"persona_{output_data['case_id']}.json"

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(output_data, indent=2, ensure_ascii=False), encoding='utf-8')

    print(f"\n[OK] Persona generated successfully")
    print(f"  Case ID: {output_data['case_id']}")
    print(f"  Client: {persona.get('persona', {}).get('primary_client', {}).get('first_name', 'N/A')} {persona.get('persona', {}).get('primary_client', {}).get('last_name', 'N/A')}")
    print(f"  Saved to: {output_file}")
    print(cost_tracker.get_summary())

    return output_data


def main():
    parser = argparse.ArgumentParser(description="Generate client personas for NEGP case studies")
    parser.add_argument("--theme", help="Theme name to use (optional, random if not specified)")
    parser.add_argument("--client-type", help="Override client type selection")
    parser.add_argument("--config", help="Path to configuration file")
    parser.add_argument("--output", help="Output JSON file path")
    parser.add_argument("--supabase-url", help="Supabase URL (or set SUPABASE_URL env var)")
    parser.add_argument("--supabase-key", help="Supabase key (or set SUPABASE_KEY env var)")
    parser.add_argument("--model", default="claude-sonnet-4-20250514",
                        choices=["claude-sonnet-4-20250514", "claude-opus-4-5-20251101"],
                        help="Claude model to use (default: sonnet for cost efficiency)")
    parser.add_argument("--list-themes", action="store_true", help="List available themes and exit")
    parser.add_argument("--list-client-types", action="store_true", help="List available client types and exit")

    args = parser.parse_args()

    # Handle list options
    if args.list_themes or args.list_client_types:
        workspace_root = Path(__file__).parent.parent.parent.parent
        config_path = Path(args.config) if args.config else workspace_root / "courses/negp/config/case_study_config.yaml"
        config = load_config(config_path)

        if args.list_themes:
            print("\nAvailable themes:")
            for theme in config.get('chapter_themes', []):
                print(f"  - {theme['name']}: {theme['description']} (Chapters {theme['chapters']})")
            print()

        if args.list_client_types:
            print("\nAvailable client types:")
            for ct_name, ct_params in config.get('client_types', {}).items():
                print(f"  - {ct_name}:")
                print(f"      Age: {ct_params['age_range'][0]}-{ct_params['age_range'][1]}")
                print(f"      Income: ${ct_params['income_range'][0]:,}-${ct_params['income_range'][1]:,}")
                print(f"      Objectives: {', '.join(ct_params.get('typical_objectives', [])[:2])}...")
            print()

        return

    # Run generation
    try:
        config_path = Path(args.config) if args.config else None
        output_file = Path(args.output) if args.output else None

        result = generate_case_persona(
            theme_name=args.theme,
            client_type_override=args.client_type,
            config_path=config_path,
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
