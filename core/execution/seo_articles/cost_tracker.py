"""
Cost Tracker for SEO Article Generation

Tracks OpenAI API token usage and calculates costs for the SEO article generation pipeline.

Pricing (as of January 2026):
- gpt-5-nano: $0.05 per 1M input, $0.40 per 1M output
- gpt-5-mini: $0.25 per 1M input, $2.00 per 1M output
- text-embedding-3-small: $0.02 per 1M tokens
"""

from dataclasses import dataclass, field
from typing import Dict, Optional, List
from datetime import datetime
import json


@dataclass
class CostTracker:
    """Tracks token usage and calculates costs for OpenAI API calls."""
    
    # Token counts by model
    gpt5_nano_input: int = 0
    gpt5_nano_output: int = 0
    gpt5_mini_input: int = 0
    gpt5_mini_output: int = 0
    embedding_tokens: int = 0
    
    # Detailed API call logs
    api_calls: List[Dict] = field(default_factory=list)
    
    # Pricing per 1M tokens (January 2026)
    PRICING = {
        'gpt-5-nano': {'input': 0.05, 'output': 0.40},
        'gpt-5-mini': {'input': 0.25, 'output': 2.00},
        'text-embedding-3-small': {'input': 0.02}
    }
    
    def add_gpt5_nano(self, input_tokens: int, output_tokens: int):
        """Track gpt-5-nano usage."""
        self.gpt5_nano_input += input_tokens
        self.gpt5_nano_output += output_tokens
    
    def add_gpt5_mini(self, input_tokens: int, output_tokens: int):
        """Track gpt-5-mini usage."""
        self.gpt5_mini_input += input_tokens
        self.gpt5_mini_output += output_tokens
    
    def add_embedding(self, tokens: int):
        """Track embedding token usage."""
        self.embedding_tokens += tokens
    
    def add_usage(self, model: str, input_tokens: int, output_tokens: int = 0, 
                  call_type: str = 'chat', context: Optional[Dict] = None):
        """
        Add usage for any supported model.
        
        Args:
            model: Model name
            input_tokens: Input token count
            output_tokens: Output token count
            call_type: Type of API call ('chat', 'embedding')
            context: Optional context dict (e.g., {'article_index': 1, 'keyword': '...'})
        """
        # Log the API call
        call_log = {
            'timestamp': datetime.utcnow().isoformat(),
            'model': model,
            'call_type': call_type,
            'input_tokens': input_tokens,
            'output_tokens': output_tokens,
            'total_tokens': input_tokens + output_tokens,
            'context': context or {}
        }
        self.api_calls.append(call_log)
        
        # Update totals
        if model == 'gpt-5-nano':
            self.add_gpt5_nano(input_tokens, output_tokens)
        elif model == 'gpt-5-mini':
            self.add_gpt5_mini(input_tokens, output_tokens)
        elif model in ('text-embedding-3-small', 'text-embedding-ada-002'):
            self.add_embedding(input_tokens)
        else:
            print(f"Warning: Unknown model {model}")
    
    def get_cost_breakdown(self) -> Dict[str, float]:
        """Calculate cost breakdown by model."""
        nano_input_cost = (self.gpt5_nano_input / 1_000_000) * self.PRICING['gpt-5-nano']['input']
        nano_output_cost = (self.gpt5_nano_output / 1_000_000) * self.PRICING['gpt-5-nano']['output']
        
        mini_input_cost = (self.gpt5_mini_input / 1_000_000) * self.PRICING['gpt-5-mini']['input']
        mini_output_cost = (self.gpt5_mini_output / 1_000_000) * self.PRICING['gpt-5-mini']['output']
        
        embedding_cost = (self.embedding_tokens / 1_000_000) * self.PRICING['text-embedding-3-small']['input']
        
        return {
            'gpt5_nano_input': nano_input_cost,
            'gpt5_nano_output': nano_output_cost,
            'gpt5_nano_total': nano_input_cost + nano_output_cost,
            'gpt5_mini_input': mini_input_cost,
            'gpt5_mini_output': mini_output_cost,
            'gpt5_mini_total': mini_input_cost + mini_output_cost,
            'embedding': embedding_cost,
            'total': nano_input_cost + nano_output_cost + mini_input_cost + mini_output_cost + embedding_cost
        }
    
    def get_total_cost(self) -> float:
        """Get total cost in dollars."""
        return self.get_cost_breakdown()['total']
    
    def get_token_summary(self) -> Dict[str, int]:
        """Get summary of token usage."""
        return {
            'gpt5_nano_input': self.gpt5_nano_input,
            'gpt5_nano_output': self.gpt5_nano_output,
            'gpt5_mini_input': self.gpt5_mini_input,
            'gpt5_mini_output': self.gpt5_mini_output,
            'embedding': self.embedding_tokens,
            'total': (self.gpt5_nano_input + self.gpt5_nano_output + 
                     self.gpt5_mini_input + self.gpt5_mini_output + 
                     self.embedding_tokens)
        }
    
    def print_summary(self):
        """Print a formatted cost summary."""
        tokens = self.get_token_summary()
        costs = self.get_cost_breakdown()
        
        print("\n" + "=" * 60)
        print("COST SUMMARY")
        print("=" * 60)
        
        if self.gpt5_nano_input > 0 or self.gpt5_nano_output > 0:
            print(f"  GPT-5-nano Input:   {tokens['gpt5_nano_input']:>10,} tokens = ${costs['gpt5_nano_input']:.6f}")
            print(f"  GPT-5-nano Output:  {tokens['gpt5_nano_output']:>10,} tokens = ${costs['gpt5_nano_output']:.6f}")
        
        if self.gpt5_mini_input > 0 or self.gpt5_mini_output > 0:
            print(f"  GPT-5-mini Input:   {tokens['gpt5_mini_input']:>10,} tokens = ${costs['gpt5_mini_input']:.6f}")
            print(f"  GPT-5-mini Output:  {tokens['gpt5_mini_output']:>10,} tokens = ${costs['gpt5_mini_output']:.6f}")
        
        if self.embedding_tokens > 0:
            print(f"  Embeddings:         {tokens['embedding']:>10,} tokens = ${costs['embedding']:.6f}")
        
        print("-" * 60)
        print(f"  TOTAL COST:         {tokens['total']:>10,} tokens = ${costs['total']:.6f}")
        print("=" * 60)
        print("  Note: Token counts are from actual API responses")
        print("        Costs are calculated using OpenAI pricing (Jan 2026)")
        print("=" * 60 + "\n")
    
    def to_dict(self) -> Dict:
        """Export tracker state to dictionary."""
        return {
            'tokens': self.get_token_summary(),
            'costs': self.get_cost_breakdown(),
            'api_calls': self.api_calls,
            'total_calls': len(self.api_calls)
        }
    
    def save_log(self, filepath: str):
        """Save detailed log to JSON file."""
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)
    
    def to_json(self) -> str:
        """Export tracker state to JSON string."""
        return json.dumps(self.to_dict(), indent=2)
    
    def merge(self, other: 'CostTracker'):
        """Merge another tracker's usage into this one."""
        self.gpt5_nano_input += other.gpt5_nano_input
        self.gpt5_nano_output += other.gpt5_nano_output
        self.gpt5_mini_input += other.gpt5_mini_input
        self.gpt5_mini_output += other.gpt5_mini_output
        self.embedding_tokens += other.embedding_tokens


# Global tracker instance for convenience
_global_tracker: Optional[CostTracker] = None


def get_tracker() -> CostTracker:
    """Get the global cost tracker instance."""
    global _global_tracker
    if _global_tracker is None:
        _global_tracker = CostTracker()
    return _global_tracker


def reset_tracker():
    """Reset the global cost tracker."""
    global _global_tracker
    _global_tracker = CostTracker()


if __name__ == "__main__":
    # Example usage
    tracker = CostTracker()
    
    # Simulate some usage
    tracker.add_gpt5_nano(2000, 500)  # Outline generation
    tracker.add_gpt5_mini(4000, 3000)  # Article generation
    tracker.add_embedding(500)  # Context retrieval
    
    print("Example cost tracking for 1 article:")
    tracker.print_summary()
