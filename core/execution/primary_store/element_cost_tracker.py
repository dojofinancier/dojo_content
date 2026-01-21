#!/usr/bin/env python3
"""
Element-level cost tracking for PrimaryStore pipeline.
Tracks costs per element and maintains a JSON file in the notes folder.

Part of Layer 3: Execution (deterministic scripts).
"""

import json
import sys
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime
from dataclasses import dataclass, field, asdict


@dataclass
class ElementUsage:
    """Usage statistics for a single element."""
    element_id: str
    last_updated: str
    
    # Perplexity Search API
    perplexity_queries: int = 0
    perplexity_cost: float = 0.0
    
    # OpenAI Embeddings
    embedding_tokens: int = 0
    embedding_cost: float = 0.0
    
    # OpenAI Chat Completions (note generation, assessments, improvements)
    chat_input_tokens: int = 0
    chat_output_tokens: int = 0
    chat_cost: float = 0.0
    
    # Breakdown by operation
    operations: Dict[str, Dict] = field(default_factory=dict)  # e.g., {"note_generation": {"tokens": 1000, "cost": 0.05}}
    
    def get_total_cost(self) -> float:
        """Calculate total cost for this element."""
        return self.perplexity_cost + self.embedding_cost + self.chat_cost
    
    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            "element_id": self.element_id,
            "last_updated": self.last_updated,
            "perplexity_queries": self.perplexity_queries,
            "perplexity_cost": self.perplexity_cost,
            "embedding_tokens": self.embedding_tokens,
            "embedding_cost": self.embedding_cost,
            "chat_input_tokens": self.chat_input_tokens,
            "chat_output_tokens": self.chat_output_tokens,
            "chat_cost": self.chat_cost,
            "total_cost": self.get_total_cost(),
            "operations": self.operations
        }


class ElementCostTracker:
    """Track costs per element and maintain aggregate totals."""
    
    # Pricing constants (per 1M tokens or per request)
    PERPLEXITY_PRICE_PER_QUERY = 0.005  # $5 / 1000
    EMBEDDING_PRICE_PER_1M = 0.02  # $0.02 per 1M tokens
    
    # GPT-5-mini pricing (as of 2025)
    GPT5_MINI_INPUT_PRICE = 0.25  # $0.25 per 1M tokens
    GPT5_MINI_OUTPUT_PRICE = 2.00  # $2.00 per 1M tokens
    
    # Other models (if used)
    GPT4O_INPUT_PRICE = 2.50
    GPT4O_OUTPUT_PRICE = 10.00
    GPT4O_MINI_INPUT_PRICE = 0.15
    GPT4O_MINI_OUTPUT_PRICE = 0.60
    
    def __init__(self, usage_file: Optional[Path] = None):
        """Initialize tracker with optional usage file path."""
        self.usage_file = usage_file
        self.elements: Dict[str, ElementUsage] = {}
        self._load()
    
    def _load(self):
        """Load usage data from JSON file."""
        if not self.usage_file or not self.usage_file.exists():
            return
        
        try:
            with open(self.usage_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Load element usage
            for elem_data in data.get("elements", []):
                elem_id = elem_data.get("element_id")
                if elem_id:
                    usage = ElementUsage(
                        element_id=elem_id,
                        last_updated=elem_data.get("last_updated", ""),
                        perplexity_queries=elem_data.get("perplexity_queries", 0),
                        perplexity_cost=elem_data.get("perplexity_cost", 0.0),
                        embedding_tokens=elem_data.get("embedding_tokens", 0),
                        embedding_cost=elem_data.get("embedding_cost", 0.0),
                        chat_input_tokens=elem_data.get("chat_input_tokens", 0),
                        chat_output_tokens=elem_data.get("chat_output_tokens", 0),
                        chat_cost=elem_data.get("chat_cost", 0.0),
                        operations=elem_data.get("operations", {})
                    )
                    self.elements[elem_id] = usage
        except Exception as e:
            print(f"  WARNING: Failed to load usage file: {e}", file=sys.stderr)
    
    def _get_or_create_element(self, element_id: str) -> ElementUsage:
        """Get existing element usage or create new."""
        if element_id not in self.elements:
            self.elements[element_id] = ElementUsage(
                element_id=element_id,
                last_updated=datetime.now().isoformat()
            )
        return self.elements[element_id]
    
    def add_perplexity_query(self, element_id: str, count: int = 1):
        """Add Perplexity search queries for an element."""
        elem = self._get_or_create_element(element_id)
        elem.perplexity_queries += count
        cost = count * self.PERPLEXITY_PRICE_PER_QUERY
        elem.perplexity_cost += cost
        elem.last_updated = datetime.now().isoformat()
    
    def add_embedding(self, element_id: str, tokens: int, operation: str = "embedding"):
        """Add embedding tokens for an element."""
        elem = self._get_or_create_element(element_id)
        elem.embedding_tokens += tokens
        cost = (tokens / 1_000_000) * self.EMBEDDING_PRICE_PER_1M
        elem.embedding_cost += cost
        elem.last_updated = datetime.now().isoformat()
        
        # Track in operations
        if operation not in elem.operations:
            elem.operations[operation] = {"tokens": 0, "cost": 0.0}
        elem.operations[operation]["tokens"] += tokens
        elem.operations[operation]["cost"] += cost
    
    def add_chat_completion(
        self,
        element_id: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        operation: str = "chat_completion"
    ):
        """Add chat completion tokens for an element."""
        elem = self._get_or_create_element(element_id)
        
        # Determine pricing based on model
        model_lower = model.lower()
        if "gpt-5" in model_lower and "mini" in model_lower:
            input_price = self.GPT5_MINI_INPUT_PRICE
            output_price = self.GPT5_MINI_OUTPUT_PRICE
        elif "gpt-4o" in model_lower and "mini" not in model_lower:
            input_price = self.GPT4O_INPUT_PRICE
            output_price = self.GPT4O_OUTPUT_PRICE
        elif "gpt-4o-mini" in model_lower or "gpt-4-mini" in model_lower:
            input_price = self.GPT4O_MINI_INPUT_PRICE
            output_price = self.GPT4O_MINI_OUTPUT_PRICE
        else:
            # Default to GPT-5-mini pricing
            input_price = self.GPT5_MINI_INPUT_PRICE
            output_price = self.GPT5_MINI_OUTPUT_PRICE
        
        input_cost = (input_tokens / 1_000_000) * input_price
        output_cost = (output_tokens / 1_000_000) * output_price
        total_cost = input_cost + output_cost
        
        elem.chat_input_tokens += input_tokens
        elem.chat_output_tokens += output_tokens
        elem.chat_cost += total_cost
        elem.last_updated = datetime.now().isoformat()
        
        # Track in operations
        if operation not in elem.operations:
            elem.operations[operation] = {"input_tokens": 0, "output_tokens": 0, "cost": 0.0}
        elem.operations[operation]["input_tokens"] += input_tokens
        elem.operations[operation]["output_tokens"] += output_tokens
        elem.operations[operation]["cost"] += total_cost
    
    def get_element_usage(self, element_id: str) -> Optional[ElementUsage]:
        """Get usage for a specific element."""
        return self.elements.get(element_id)
    
    def get_totals(self) -> Dict:
        """Get aggregate totals across all elements."""
        totals = {
            "perplexity_queries": 0,
            "perplexity_cost": 0.0,
            "embedding_tokens": 0,
            "embedding_cost": 0.0,
            "chat_input_tokens": 0,
            "chat_output_tokens": 0,
            "chat_cost": 0.0,
            "total_cost": 0.0,
            "element_count": len(self.elements)
        }
        
        for elem in self.elements.values():
            totals["perplexity_queries"] += elem.perplexity_queries
            totals["perplexity_cost"] += elem.perplexity_cost
            totals["embedding_tokens"] += elem.embedding_tokens
            totals["embedding_cost"] += elem.embedding_cost
            totals["chat_input_tokens"] += elem.chat_input_tokens
            totals["chat_output_tokens"] += elem.chat_output_tokens
            totals["chat_cost"] += elem.chat_cost
        
        totals["total_cost"] = (
            totals["perplexity_cost"] +
            totals["embedding_cost"] +
            totals["chat_cost"]
        )
        
        return totals
    
    def save(self):
        """Save usage data to JSON file."""
        if not self.usage_file:
            return
        
        # Ensure directory exists
        self.usage_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Prepare data
        data = {
            "last_updated": datetime.now().isoformat(),
            "totals": self.get_totals(),
            "elements": [elem.to_dict() for elem in sorted(self.elements.values(), key=lambda x: x.element_id)]
        }
        
        # Write to file
        try:
            with open(self.usage_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"  WARNING: Failed to save usage file: {e}", file=sys.stderr)
    
    def get_summary(self) -> str:
        """Get formatted summary of usage."""
        totals = self.get_totals()
        
        summary = f"""
Element Cost Tracking Summary:
  Elements tracked: {totals['element_count']}
  
  Perplexity Search:  {totals['perplexity_queries']:,} queries = ${totals['perplexity_cost']:.4f}
  OpenAI Embeddings:  {totals['embedding_tokens']:,} tokens = ${totals['embedding_cost']:.4f}
  OpenAI Chat:        {totals['chat_input_tokens']:,} in + {totals['chat_output_tokens']:,} out = ${totals['chat_cost']:.4f}
  {'-' * 60}
  Total Cost:         ${totals['total_cost']:.4f}
"""
        return summary


def get_tracker(course: str = "erci", notes_dir: Optional[Path] = None) -> ElementCostTracker:
    """Get or create element cost tracker for a course."""
    if notes_dir is None:
        notes_dir = Path(f"courses/{course}/output/notes")
    
    usage_file = notes_dir / "api_usage.json"
    return ElementCostTracker(usage_file)
