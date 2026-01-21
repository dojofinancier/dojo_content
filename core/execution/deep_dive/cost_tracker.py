#!/usr/bin/env python3
"""
Cost tracking utility for OpenAI API usage.
Tracks tokens and calculates costs based on OpenAI pricing.

Pricing (as of 2025):
- GPT-5-mini: $0.25 per 1M input tokens, $2.00 per 1M output tokens
- text-embedding-3-small: $0.02 per 1M tokens
"""

from typing import Dict
from dataclasses import dataclass, field


@dataclass
class CostTracker:
    """Track API costs across the workflow."""
    
    # GPT-5-mini costs
    gpt5_mini_input_tokens: int = 0
    gpt5_mini_output_tokens: int = 0
    
    # Embedding costs
    embedding_tokens: int = 0
    
    # Pricing (per 1M tokens)
    GPT5_MINI_INPUT_PRICE = 0.25  # $0.25 per 1M tokens
    GPT5_MINI_OUTPUT_PRICE = 2.00  # $2.00 per 1M tokens
    EMBEDDING_PRICE = 0.02  # $0.02 per 1M tokens
    
    def add_chat_completion(self, usage: Dict) -> None:
        """Add tokens from a chat completion API response."""
        if usage:
            self.gpt5_mini_input_tokens += usage.get("prompt_tokens", 0)
            self.gpt5_mini_output_tokens += usage.get("completion_tokens", 0)
    
    def add_embedding(self, tokens: int) -> None:
        """Add tokens from an embedding API call."""
        self.embedding_tokens += tokens
    
    def get_total_cost(self) -> float:
        """Calculate total cost in USD."""
        gpt5_input_cost = (self.gpt5_mini_input_tokens / 1_000_000) * self.GPT5_MINI_INPUT_PRICE
        gpt5_output_cost = (self.gpt5_mini_output_tokens / 1_000_000) * self.GPT5_MINI_OUTPUT_PRICE
        embedding_cost = (self.embedding_tokens / 1_000_000) * self.EMBEDDING_PRICE
        
        return gpt5_input_cost + gpt5_output_cost + embedding_cost
    
    def get_breakdown(self) -> Dict[str, float]:
        """Get cost breakdown by category."""
        return {
            "gpt5_mini_input": (self.gpt5_mini_input_tokens / 1_000_000) * self.GPT5_MINI_INPUT_PRICE,
            "gpt5_mini_output": (self.gpt5_mini_output_tokens / 1_000_000) * self.GPT5_MINI_OUTPUT_PRICE,
            "embeddings": (self.embedding_tokens / 1_000_000) * self.EMBEDDING_PRICE,
            "total": self.get_total_cost()
        }
    
    def get_summary(self) -> str:
        """Get a formatted cost summary string."""
        breakdown = self.get_breakdown()
        return f"""
Cost Summary:
  GPT-5-mini Input:  {self.gpt5_mini_input_tokens:,} tokens = ${breakdown['gpt5_mini_input']:.4f}
  GPT-5-mini Output: {self.gpt5_mini_output_tokens:,} tokens = ${breakdown['gpt5_mini_output']:.4f}
  Embeddings:        {self.embedding_tokens:,} tokens = ${breakdown['embeddings']:.4f}
  {'-' * 45}
  Total Cost:       ${breakdown['total']:.4f}
"""
