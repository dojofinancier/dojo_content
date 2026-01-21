#!/usr/bin/env python3
"""
Cost tracking for PrimaryStore pipeline.
Tracks Perplexity, OpenAI embeddings, and Claude/GPT API costs.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime
from dataclasses import dataclass, field, asdict


@dataclass
class CostEntry:
    """Single cost entry."""
    timestamp: str
    stage: str  # perplexity_search, openai_embeddings, claude_note_generation, etc.
    element_id: Optional[str] = None
    operation: Optional[str] = None
    tokens_input: int = 0
    tokens_output: int = 0
    requests: int = 0
    cost: float = 0.0
    notes: Optional[str] = None


@dataclass
class CostTracker:
    """Track costs across the PrimaryStore pipeline."""
    
    # Perplexity Search API
    perplexity_queries: int = 0
    perplexity_cost: float = 0.0  # $5 per 1000 requests = $0.005 per query
    
    # OpenAI Embeddings
    embedding_tokens: int = 0
    embedding_cost: float = 0.0  # $0.02 per 1M tokens
    
    # Claude/GPT for note generation
    note_input_tokens: int = 0
    note_output_tokens: int = 0
    note_cost: float = 0.0  # Varies by model
    
    # Pricing constants
    PERPLEXITY_PRICE_PER_QUERY = 0.005  # $5 / 1000
    EMBEDDING_PRICE_PER_1M = 0.02
    CLAUDE_OPUS_INPUT_PRICE = 15.00  # per 1M tokens
    CLAUDE_OPUS_OUTPUT_PRICE = 75.00  # per 1M tokens
    GPT4O_INPUT_PRICE = 2.50  # per 1M tokens
    GPT4O_OUTPUT_PRICE = 10.00  # per 1M tokens
    GPT4O_MINI_INPUT_PRICE = 0.15  # per 1M tokens
    GPT4O_MINI_OUTPUT_PRICE = 0.60  # per 1M tokens
    
    entries: list = field(default_factory=list)
    
    def add_perplexity_query(self, count: int = 1):
        """Add Perplexity search queries."""
        self.perplexity_queries += count
        cost = count * self.PERPLEXITY_PRICE_PER_QUERY
        self.perplexity_cost += cost
        
        self.entries.append(CostEntry(
            timestamp=datetime.now().isoformat(),
            stage="perplexity_search",
            requests=count,
            cost=cost
        ))
    
    def add_embedding(self, tokens: int):
        """Add embedding tokens."""
        self.embedding_tokens += tokens
        cost = (tokens / 1_000_000) * self.EMBEDDING_PRICE_PER_1M
        self.embedding_cost += cost
        
        self.entries.append(CostEntry(
            timestamp=datetime.now().isoformat(),
            stage="openai_embeddings",
            tokens_input=tokens,
            cost=cost
        ))
    
    def add_note_generation(self, model: str, input_tokens: int, output_tokens: int, element_id: Optional[str] = None):
        """Add note generation costs."""
        self.note_input_tokens += input_tokens
        self.note_output_tokens += output_tokens
        
        # Determine pricing based on model
        model_lower = model.lower()
        if "opus" in model_lower:
            input_price = self.CLAUDE_OPUS_INPUT_PRICE
            output_price = self.CLAUDE_OPUS_OUTPUT_PRICE
        elif "gpt-5" in model_lower and "mini" not in model_lower:
            # GPT-5 (full) - use GPT-4o pricing as placeholder (update when pricing available)
            input_price = self.GPT4O_INPUT_PRICE
            output_price = self.GPT4O_OUTPUT_PRICE
        elif "gpt-5" in model_lower or "gpt-4o-mini" in model_lower or "gpt-4-mini" in model_lower:
            # GPT-5-mini or GPT-4o-mini
            input_price = self.GPT4O_MINI_INPUT_PRICE
            output_price = self.GPT4O_MINI_OUTPUT_PRICE
        elif "gpt-4o" in model_lower and "mini" not in model_lower:
            input_price = self.GPT4O_INPUT_PRICE
            output_price = self.GPT4O_OUTPUT_PRICE
        else:
            # Default to mini pricing
            input_price = self.GPT4O_MINI_INPUT_PRICE
            output_price = self.GPT4O_MINI_OUTPUT_PRICE
        
        input_cost = (input_tokens / 1_000_000) * input_price
        output_cost = (output_tokens / 1_000_000) * output_price
        total_cost = input_cost + output_cost
        self.note_cost += total_cost
        
        self.entries.append(CostEntry(
            timestamp=datetime.now().isoformat(),
            stage="note_generation",
            element_id=element_id,
            operation=model,
            tokens_input=input_tokens,
            tokens_output=output_tokens,
            cost=total_cost
        ))
    
    def get_total_cost(self) -> float:
        """Calculate total cost."""
        return self.perplexity_cost + self.embedding_cost + self.note_cost
    
    def get_breakdown(self) -> Dict[str, float]:
        """Get cost breakdown by category."""
        return {
            "perplexity_search": self.perplexity_cost,
            "openai_embeddings": self.embedding_cost,
            "note_generation": self.note_cost,
            "total": self.get_total_cost()
        }
    
    def get_summary(self) -> str:
        """Get formatted cost summary."""
        breakdown = self.get_breakdown()
        return f"""
Cost Summary:
  Perplexity Search:  {self.perplexity_queries:,} queries = ${breakdown['perplexity_search']:.4f}
  OpenAI Embeddings:  {self.embedding_tokens:,} tokens = ${breakdown['openai_embeddings']:.4f}
  Note Generation:    {self.note_input_tokens:,} in + {self.note_output_tokens:,} out = ${breakdown['note_generation']:.4f}
  {'-' * 60}
  Total Cost:        ${breakdown['total']:.4f}
"""
    
    def save(self, file_path: Path):
        """Save cost log to JSON file."""
        data = {
            "tracked_at": datetime.now().isoformat(),
            "summary": {
                "perplexity_queries": self.perplexity_queries,
                "perplexity_cost": self.perplexity_cost,
                "embedding_tokens": self.embedding_tokens,
                "embedding_cost": self.embedding_cost,
                "note_input_tokens": self.note_input_tokens,
                "note_output_tokens": self.note_output_tokens,
                "note_cost": self.note_cost,
                "total_cost": self.get_total_cost()
            },
            "breakdown": self.get_breakdown(),
            "entries": [asdict(entry) for entry in self.entries]
        }
        
        file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
    
    @classmethod
    def load(cls, file_path: Path) -> 'CostTracker':
        """Load cost log from JSON file."""
        if not file_path.exists():
            return cls()
        
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        tracker = cls()
        summary = data.get("summary", {})
        tracker.perplexity_queries = summary.get("perplexity_queries", 0)
        tracker.perplexity_cost = summary.get("perplexity_cost", 0.0)
        tracker.embedding_tokens = summary.get("embedding_tokens", 0)
        tracker.embedding_cost = summary.get("embedding_cost", 0.0)
        tracker.note_input_tokens = summary.get("note_input_tokens", 0)
        tracker.note_output_tokens = summary.get("note_output_tokens", 0)
        tracker.note_cost = summary.get("note_cost", 0.0)
        
        # Load entries
        for entry_data in data.get("entries", []):
            tracker.entries.append(CostEntry(**entry_data))
        
        return tracker


def main():
    parser = argparse.ArgumentParser(description="Track and report costs for PrimaryStore pipeline")
    parser.add_argument("--log-file", required=True, help="Path to cost log JSON file")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--add-perplexity", type=int, help="Add Perplexity queries")
    parser.add_argument("--add-embedding", type=int, help="Add embedding tokens")
    parser.add_argument("--add-note", nargs=4, metavar=("MODEL", "INPUT_TOKENS", "OUTPUT_TOKENS", "ELEMENT_ID"),
                       help="Add note generation cost")
    parser.add_argument("--report", action="store_true", help="Print cost report")
    
    args = parser.parse_args()
    
    log_path = Path(args.log_file)
    
    # Load or create tracker
    tracker = CostTracker.load(log_path)
    
    # Add costs if specified
    if args.add_perplexity:
        tracker.add_perplexity_query(args.add_perplexity)
        print(f"Added {args.add_perplexity} Perplexity queries")
    
    if args.add_embedding:
        tracker.add_embedding(args.add_embedding)
        print(f"Added {args.add_embedding} embedding tokens")
    
    if args.add_note:
        model, input_tokens, output_tokens, element_id = args.add_note
        tracker.add_note_generation(model, int(input_tokens), int(output_tokens), element_id)
        print(f"Added note generation cost for {element_id}")
    
    # Save tracker
    tracker.save(log_path)
    
    # Print report if requested
    if args.report or not any([args.add_perplexity, args.add_embedding, args.add_note]):
        print(tracker.get_summary())
        print(f"\nCost log saved to: {log_path}")


if __name__ == "__main__":
    main()
