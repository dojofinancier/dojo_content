#!/usr/bin/env python3
"""
Multi-Stage MCQ Generation Pipeline - Claude API Version

Uses tiered model approach:
- Haiku 4.5: Content analysis, validation (cost-efficient)
- Opus 4.5: Stage 1 core question generation (highest quality)
- Sonnet 4.5: Stages 2-3 distractors and explanations (balanced)

Implements prompt caching for chunk content to reduce costs.
"""

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple

try:
    import anthropic
except ImportError:
    print("Error: anthropic not installed. Install with: pip install anthropic")
    sys.exit(1)


class MultiStagePipelineClaude:
    """Orchestrates the multi-stage MCQ generation process using Claude API."""

    # Model constants (4.5 series)
    MODEL_HAIKU = "claude-haiku-4-5-20251001"
    MODEL_SONNET = "claude-sonnet-4-5-20250929"
    MODEL_OPUS = "claude-opus-4-5-20251101"

    def __init__(
        self,
        api_key: str,
        prompts_dir: str = "prompts",
        output_dir: str = ".tmp/pipeline",
        verbose: bool = True,
        max_chunks_per_batch: int = 5,  # Back to 5 for better context
        max_chunk_length: int = 6000,   # Reduced from 8000 for efficiency
        cached_content_analysis: Optional[Dict] = None  # Accept cached analysis
    ):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.prompts_dir = Path(prompts_dir)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.verbose = verbose
        self.max_chunks_per_batch = max_chunks_per_batch
        self.max_chunk_length = max_chunk_length

        # Load prompt templates
        self.prompts = self._load_prompts()

        # Track chunk usage for smart selection
        self.chunk_usage = []
        self.all_chunks = []

        # Use cached content analysis if provided (optimization #2)
        self.question_types_guidance = cached_content_analysis

        # Cache for prompt caching
        self.cached_chunks_text = None

        # Statistics tracking (combined stage2_3 replaces separate stage2/stage3)
        self.stats = {
            "stage1": {"success": 0, "failed": 0, "input_tokens": 0, "output_tokens": 0, "cache_read": 0, "cache_write": 0},
            "stage2_3": {"success": 0, "failed": 0, "input_tokens": 0, "output_tokens": 0},  # Combined stage
            "content_analysis": {"success": 0, "failed": 0, "input_tokens": 0, "output_tokens": 0},
            "total_questions_in": 0,
            "total_questions_out": 0,
        }

    def _load_prompts(self) -> Dict[str, str]:
        """Load all stage prompt templates."""
        prompts = {}

        prompt_files = {
            "stage1": "stage1_core_question.txt",
            "stage2": "stage2_distractors.txt",
            "stage3": "stage3_explanations.txt",
            "stage2_3": "stage2_3_combined.txt",  # Combined prompt for efficiency
        }

        for stage, filename in prompt_files.items():
            filepath = self.prompts_dir / filename
            if filepath.exists():
                prompts[stage] = filepath.read_text(encoding='utf-8')
            else:
                if stage != "stage2_3":  # Combined prompt is optional
                    print(f"Warning: Prompt file not found: {filepath}")
                prompts[stage] = None

        return prompts

    def _log(self, message: str):
        """Log a message if verbose mode is enabled."""
        if self.verbose:
            print(message)

    def _call_api(
        self,
        prompt: str,
        system_message: str,
        model: str,
        use_cache: bool = False,
        cached_content: str = None,
        max_retries: int = 3
    ) -> Tuple[Optional[Dict], Dict]:
        """
        Call the Claude API with retry logic.

        Args:
            prompt: User prompt
            system_message: System message
            model: Model to use
            use_cache: Whether to use prompt caching for content
            cached_content: Content to cache (prepended to prompt)
            max_retries: Maximum retry attempts
        """
        for attempt in range(max_retries):
            try:
                # Build messages
                if use_cache and cached_content:
                    # Use prompt caching: put cacheable content in a separate block
                    messages = [
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "text",
                                    "text": cached_content,
                                    "cache_control": {"type": "ephemeral"}
                                },
                                {
                                    "type": "text",
                                    "text": prompt
                                }
                            ]
                        }
                    ]
                else:
                    messages = [
                        {"role": "user", "content": prompt}
                    ]

                # Call API
                response = self.client.messages.create(
                    model=model,
                    max_tokens=4096,
                    system=system_message + "\n\nIMPORTANT: Respond ONLY with valid JSON. No markdown, no code blocks, no explanations outside the JSON.",
                    messages=messages
                )

                # Parse response
                content = response.content[0].text

                # Clean up response if wrapped in markdown
                if content.startswith("```json"):
                    content = content[7:]
                if content.startswith("```"):
                    content = content[3:]
                if content.endswith("```"):
                    content = content[:-3]
                content = content.strip()

                result = json.loads(content)

                # Track token usage
                token_usage = {
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                }

                # Track cache usage if available
                if hasattr(response.usage, 'cache_creation_input_tokens'):
                    token_usage["cache_write"] = response.usage.cache_creation_input_tokens
                if hasattr(response.usage, 'cache_read_input_tokens'):
                    token_usage["cache_read"] = response.usage.cache_read_input_tokens

                return result, token_usage

            except json.JSONDecodeError as e:
                self._log(f"  JSON parse error (attempt {attempt + 1}): {e}")
                self._log(f"  Response was: {content[:500]}...")
                if attempt == max_retries - 1:
                    return None, {"error": str(e)}

            except anthropic.RateLimitError as e:
                self._log(f"  Rate limit error (attempt {attempt + 1}): {e}")
                wait_time = 2 ** (attempt + 2)  # 4, 8, 16 seconds
                self._log(f"  Waiting {wait_time} seconds...")
                time.sleep(wait_time)
                if attempt == max_retries - 1:
                    return None, {"error": str(e)}

            except Exception as e:
                self._log(f"  API error (attempt {attempt + 1}): {e}")
                if attempt == max_retries - 1:
                    return None, {"error": str(e)}
                time.sleep(2 ** attempt)

        return None, {"error": "Max retries exceeded"}

    def _select_relevant_chunks(self, count: int) -> str:
        """Select relevant chunks for question generation with rotation."""
        if not self.all_chunks:
            return ""

        if len(self.chunk_usage) != len(self.all_chunks):
            self.chunk_usage = [0] * len(self.all_chunks)

        selected_indices = []
        for _ in range(min(count, self.max_chunks_per_batch)):
            min_usage = min(self.chunk_usage)
            least_used_idx = self.chunk_usage.index(min_usage)
            if least_used_idx not in selected_indices:
                selected_indices.append(least_used_idx)
                self.chunk_usage[least_used_idx] += 1

        if len(selected_indices) < self.max_chunks_per_batch and len(self.all_chunks) > len(selected_indices):
            expanded_indices = set(selected_indices)
            for idx in selected_indices:
                if idx > 0 and len(expanded_indices) < self.max_chunks_per_batch:
                    expanded_indices.add(idx - 1)
                if idx < len(self.all_chunks) - 1 and len(expanded_indices) < self.max_chunks_per_batch:
                    expanded_indices.add(idx + 1)
            selected_indices = sorted(expanded_indices)

        selected_chunks = []
        for idx in selected_indices:
            chunk = self.all_chunks[idx]
            if len(chunk) > self.max_chunk_length:
                chunk = chunk[:self.max_chunk_length//2] + "\n[...]\n" + chunk[-self.max_chunk_length//2:]
            selected_chunks.append(chunk)

        return "\n\n---\n\n".join(selected_chunks)

    def _analyze_content_types(self) -> Optional[Dict]:
        """Analyze chunks to determine appropriate question types using Haiku."""
        if not self.all_chunks:
            return None

        self._log("  Analyzing content with Haiku 4.5...")

        combined_text = "\n\n---\n\n".join(self.all_chunks)
        max_length = 12000
        if len(combined_text) > max_length:
            combined_text = combined_text[:max_length//2] + "\n\n[...]\n\n" + combined_text[-max_length//2:]

        question_types_description = """
1. Definition / Connaissance factuelle - Questions courtes testant la memorisation de concepts cles
2. Distinction / Comparaison - Questions comparant des concepts proches
3. Calcul financier - Questions necessitant des calculs numeriques
4. Scenario client (KYC/convenance) - Questions avec contexte client
5. Reglementation et conformite - Questions sur obligations, regles, KYC
6. Mesures du risque et du rendement - Questions interpretant des indicateurs
7. Classification / Categorisation - Questions associant produits a categories
8. Piege / Distracteurs cognitifs - Questions "trouver l'incorrect"
"""

        prompt = f"""Analysez le contenu suivant et determinez quels types de questions sont les plus appropries.

CONTENU A ANALYSER:
{combined_text}

TYPES DE QUESTIONS DISPONIBLES:
{question_types_description}

Retournez votre reponse en JSON:
{{
  "recommended_types": {{
    "1": {{"score": 0.0-1.0, "reason": "Pourquoi ce type convient"}},
    "2": {{"score": 0.0-1.0, "reason": "Pourquoi ce type convient"}}
  }},
  "summary": "Resume de l'analyse du contenu"
}}"""

        system_msg = (
            "Vous etes un expert en analyse de contenu pedagogique. "
            "Analysez le contenu et recommandez les types de questions les plus appropries."
        )

        result, tokens = self._call_api(prompt, system_msg, model=self.MODEL_HAIKU)

        if result:
            self.stats["content_analysis"]["success"] += 1
            self.stats["content_analysis"]["input_tokens"] += tokens.get("input_tokens", 0)
            self.stats["content_analysis"]["output_tokens"] += tokens.get("output_tokens", 0)
        else:
            self.stats["content_analysis"]["failed"] += 1

        if result and "recommended_types" in result:
            recommended = result["recommended_types"]
            type_names = {
                "1": "definition", "2": "distinction", "3": "calcul", "4": "scenario",
                "5": "reglementation", "6": "mesure_risque", "7": "classification", "8": "piege"
            }

            formatted = {}
            for type_id, info in recommended.items():
                if isinstance(info, dict) and "score" in info:
                    score = float(info.get("score", 0))
                    if score >= 0.3:
                        formatted[type_id] = {
                            "name": type_names.get(type_id, "unknown"),
                            "score": score,
                            "reason": info.get("reason", "")
                        }

            if "4" not in formatted:
                formatted["4"] = {"name": "scenario", "score": 0.5, "reason": "Type polyvalent"}

            return dict(sorted(formatted.items(), key=lambda x: x[1]["score"], reverse=True)) if formatted else None

        return {"4": {"name": "scenario", "score": 0.5, "reason": "Default"}}

    def stage1_generate_core(
        self,
        text: str,
        count: int,
        previous_questions: str = ""
    ) -> List[Dict]:
        """Stage 1: Generate core questions with Opus 4.5 (highest quality)."""
        self._log(f"\n{'='*60}")
        self._log("STAGE 1: Core Question Generation (Opus 4.5)")
        self._log(f"{'='*60}")

        if not self.prompts.get("stage1"):
            raise ValueError("Stage 1 prompt not loaded")

        question_types_guidance = ""
        if self.question_types_guidance:
            guidance_lines = ["## Types de Questions Recommandes", ""]
            for type_id, type_info in self.question_types_guidance.items():
                guidance_lines.append(f"### Type {type_id}: {type_info['name']} (score: {type_info['score']:.2f})")
            guidance_lines.append("")
            question_types_guidance = "\n".join(guidance_lines)

        # Build prompt without text (text will be cached separately)
        prompt_template = self.prompts["stage1"].format(
            text="{CACHED_TEXT}",  # Placeholder
            count=count,
            previous_questions=previous_questions,
            question_types_guidance=question_types_guidance
        )

        # Split prompt: cached part (text) and non-cached part (instructions)
        prompt_without_text = prompt_template.replace("{CACHED_TEXT}", "")

        system_msg = (
            "Vous etes un expert dans la creation de questions a choix multiples "
            "pour les examens de finance reglementaire canadienne."
        )

        # Use prompt caching for the text content
        result, tokens = self._call_api(
            prompt=prompt_without_text,
            system_message=system_msg,
            model=self.MODEL_OPUS,
            use_cache=True,
            cached_content=f"## Texte Source\n\n{text}"
        )

        if result and "questions" in result:
            questions = result["questions"]
            self.stats["stage1"]["success"] += len(questions)
            self.stats["stage1"]["input_tokens"] += tokens.get("input_tokens", 0)
            self.stats["stage1"]["output_tokens"] += tokens.get("output_tokens", 0)
            self.stats["stage1"]["cache_read"] += tokens.get("cache_read", 0)
            self.stats["stage1"]["cache_write"] += tokens.get("cache_write", 0)
            self._log(f"  Generated {len(questions)} core questions")
            self._log(f"  Tokens - Input: {tokens.get('input_tokens', 0)}, Output: {tokens.get('output_tokens', 0)}")
            if tokens.get("cache_read"):
                self._log(f"  Cache read: {tokens.get('cache_read')} tokens")
            if tokens.get("cache_write"):
                self._log(f"  Cache write: {tokens.get('cache_write')} tokens")
            return questions
        else:
            self.stats["stage1"]["failed"] += count
            self._log(f"  Failed to generate questions: {tokens}")
            return []

    def stage2_generate_distractors(self, question: Dict) -> Dict:
        """Stage 2: Generate distractors with Sonnet 4.5 (balanced)."""
        if not self.prompts.get("stage2"):
            raise ValueError("Stage 2 prompt not loaded")

        correct_text = question.get("correct_answer_text", "")
        correct_length = len(correct_text)
        target_min = int(correct_length * 0.8)
        target_max = int(correct_length * 1.2)

        prompt = self.prompts["stage2"].format(
            question=question.get("question", ""),
            correct_answer_text=correct_text,
            concept_tested=question.get("concept_tested", ""),
            justification=question.get("justification", ""),
            correct_answer_length=correct_length,
            target_min=target_min,
            target_max=target_max
        )

        system_msg = (
            "Vous etes un expert en conception de distracteurs pour examens. "
            "Creez des distracteurs 'presque corrects' - plausibles mais incorrects."
        )

        result, tokens = self._call_api(prompt, system_msg, model=self.MODEL_SONNET)

        if result and "distractors" in result:
            self.stats["stage2"]["success"] += 1
            self.stats["stage2"]["input_tokens"] += tokens.get("input_tokens", 0)
            self.stats["stage2"]["output_tokens"] += tokens.get("output_tokens", 0)
            return result
        else:
            self.stats["stage2"]["failed"] += 1
            return {"distractors": [], "error": tokens}

    def stage3_generate_explanation(self, assembled_question: Dict) -> Dict:
        """Stage 3: Generate explanation with Sonnet 4.5 (balanced)."""
        if not self.prompts.get("stage3"):
            raise ValueError("Stage 3 prompt not loaded")

        options = assembled_question.get("options", {})
        correct_letter = assembled_question.get("correct_answer", "A")

        prompt = self.prompts["stage3"].format(
            question=assembled_question.get("question", ""),
            option_a=options.get("A", ""),
            option_b=options.get("B", ""),
            option_c=options.get("C", ""),
            option_d=options.get("D", ""),
            correct_letter=correct_letter,
            concept_tested=assembled_question.get("concept_tested", "")
        )

        system_msg = (
            "Vous etes un expert en pedagogie pour examens de finance. "
            "Redigez des explications claires et educatives."
        )

        result, tokens = self._call_api(prompt, system_msg, model=self.MODEL_SONNET)

        if result and "explanation" in result:
            self.stats["stage3"]["success"] += 1
            self.stats["stage3"]["input_tokens"] += tokens.get("input_tokens", 0)
            self.stats["stage3"]["output_tokens"] += tokens.get("output_tokens", 0)
            return result
        else:
            self.stats["stage3"]["failed"] += 1
            return {"explanation": "", "error": tokens}

    def stage2_3_combined(self, core: Dict) -> Dict:
        """
        Combined Stage 2+3: Generate distractors AND explanation in a single API call.
        This is more efficient than two separate calls (optimization #6).
        """
        if not self.prompts.get("stage2_3"):
            # Fallback to separate calls if combined prompt not available
            return None

        correct_text = core.get("correct_answer_text", "")
        correct_length = len(correct_text)
        target_min = int(correct_length * 0.8)
        target_max = int(correct_length * 1.2)

        prompt = self.prompts["stage2_3"].format(
            question=core.get("question", ""),
            correct_answer_text=correct_text,
            concept_tested=core.get("concept_tested", ""),
            justification=core.get("justification", ""),
            correct_answer_length=correct_length,
            target_min=target_min,
            target_max=target_max
        )

        system_msg = (
            "Vous etes un expert en conception de questions a choix multiples pour examens de finance. "
            "Generez des distracteurs de haute qualite et une explication pedagogique."
        )

        result, tokens = self._call_api(prompt, system_msg, model=self.MODEL_SONNET)

        if result and "distractors" in result and "explanation" in result:
            self.stats["stage2_3"]["success"] += 1
            self.stats["stage2_3"]["input_tokens"] += tokens.get("input_tokens", 0)
            self.stats["stage2_3"]["output_tokens"] += tokens.get("output_tokens", 0)
            return result
        else:
            self.stats["stage2_3"]["failed"] += 1
            return None

    def assemble_question(self, core: Dict, distractors: Dict, question_index: int) -> Dict:
        """Assemble a complete question from Stage 1 and Stage 2 outputs."""
        distractor_texts = [d.get("text", "") for d in distractors.get("distractors", [])]

        while len(distractor_texts) < 3:
            distractor_texts.append("[DISTRACTOR GENERATION FAILED]")

        options = {
            "A": core.get("correct_answer_text", ""),
            "B": distractor_texts[0],
            "C": distractor_texts[1],
            "D": distractor_texts[2],
        }

        return {
            "question_id": f"q_{question_index:04d}",
            "question": core.get("question", ""),
            "options": options,
            "correct_answer": "A",
            "concept_tested": core.get("concept_tested", ""),
            "difficulty_notes": core.get("difficulty_notes", ""),
            "distractor_metadata": [
                {
                    "error_type": d.get("error_type", ""),
                    "plausibility": d.get("plausibility", "")
                }
                for d in distractors.get("distractors", [])
            ],
            "pipeline_metadata": {
                "stage1_complete": True,
                "stage2_complete": len(distractor_texts) == 3,
                "timestamp": datetime.now().isoformat(),
                "models": {
                    "stage1": self.MODEL_OPUS,
                    "stage2": self.MODEL_SONNET,
                    "stage3": self.MODEL_SONNET
                }
            }
        }

    def assemble_question_combined(self, core: Dict, combined_result: Dict, question_index: int) -> Dict:
        """Assemble a complete question from Stage 1 and combined Stage 2+3 outputs."""
        distractor_texts = [d.get("text", "") for d in combined_result.get("distractors", [])]

        while len(distractor_texts) < 3:
            distractor_texts.append("[DISTRACTOR GENERATION FAILED]")

        options = {
            "A": core.get("correct_answer_text", ""),
            "B": distractor_texts[0],
            "C": distractor_texts[1],
            "D": distractor_texts[2],
        }

        return {
            "question_id": f"q_{question_index:04d}",
            "question": core.get("question", ""),
            "options": options,
            "correct_answer": "A",
            "explanation": combined_result.get("explanation", core.get("justification", "")),
            "concept_tested": core.get("concept_tested", ""),
            "difficulty_notes": core.get("difficulty_notes", ""),
            "distractor_metadata": [
                {
                    "error_type": d.get("error_type", ""),
                    "plausibility": d.get("plausibility", "")
                }
                for d in combined_result.get("distractors", [])
            ],
            "pipeline_metadata": {
                "stage1_complete": True,
                "stage2_3_complete": len(distractor_texts) == 3 and bool(combined_result.get("explanation")),
                "timestamp": datetime.now().isoformat(),
                "models": {
                    "stage1": self.MODEL_OPUS,
                    "stage2_3": self.MODEL_SONNET  # Combined stage
                }
            }
        }

    def process_question_combined(self, core: Dict, question_index: int) -> Tuple[int, Optional[Dict]]:
        """Process a question through combined Stage 2+3 (for parallelization)."""
        combined_result = self.stage2_3_combined(core)
        if not combined_result:
            return question_index, None
        assembled = self.assemble_question_combined(core, combined_result, question_index)
        return question_index, assembled

    def process_question_stage2(self, core: Dict, question_index: int) -> Tuple[int, Optional[Dict]]:
        """Process Stage 2 only (for parallelization)."""
        distractors = self.stage2_generate_distractors(core)
        if not distractors.get("distractors"):
            return question_index, None
        return question_index, {"core": core, "distractors": distractors}

    def process_question_stage3(self, assembled: Dict, question_index: int) -> Tuple[int, Optional[str]]:
        """Process Stage 3 only (for parallelization)."""
        explanation_result = self.stage3_generate_explanation(assembled)
        explanation = explanation_result.get("explanation")
        if not explanation:
            explanation = assembled.get("concept_tested", "")
        return question_index, explanation

    def run_pipeline(
        self,
        text: str,
        count: int,
        batch_size: int = 3,
        parallel_stages: bool = True,
        max_workers: int = 3,
        rejected_questions_feedback: str = ""
    ) -> List[Dict]:
        """Run the complete multi-stage pipeline with Claude API (optimized)."""
        self._log(f"\n{'='*60}")
        self._log("MULTI-STAGE MCQ GENERATION PIPELINE (Claude API - Optimized)")
        self._log(f"{'='*60}")
        self._log(f"Target: {count} questions")
        self._log(f"Models: Opus (Stage 1), Sonnet (Combined Stage 2+3), Haiku (Analysis)")
        self._log(f"Batch size: {batch_size}")
        self._log(f"Parallel stages: {parallel_stages}")
        self._log(f"Max chunks per batch: {self.max_chunks_per_batch}")

        # Load chunks if text is a directory path
        if isinstance(text, str) and Path(text).is_dir():
            chunk_files = sorted(Path(text).glob("chunk_*.txt"))
            self.all_chunks = [f.read_text(encoding='utf-8') for f in chunk_files]
            self.chunk_usage = [0] * len(self.all_chunks)
            self._log(f"Loaded {len(self.all_chunks)} chunks from directory")

            # Only analyze if not already cached (optimization #2)
            if self.question_types_guidance:
                self._log("\nUsing cached content analysis (skipping API call)")
                self._log(f"  Recommended: {', '.join([t['name'] for t in self.question_types_guidance.values()])}")
            else:
                self._log("\nAnalyzing content for appropriate question types...")
                self.question_types_guidance = self._analyze_content_types()
                if self.question_types_guidance:
                    self._log(f"  Recommended: {', '.join([t['name'] for t in self.question_types_guidance.values()])}")

            text_for_stage1 = self._select_relevant_chunks(count)
        else:
            if isinstance(text, str):
                chunks = text.split("\n\n---\n\n")
                if len(chunks) == 1:
                    chunk_size = self.max_chunk_length
                    chunks = [text[i:i+chunk_size] for i in range(0, len(text), chunk_size)]
                self.all_chunks = chunks
                self.chunk_usage = [0] * len(self.all_chunks)

                # Only analyze if not already cached
                if self.question_types_guidance:
                    self._log("\nUsing cached content analysis (skipping API call)")
                else:
                    self._log("\nAnalyzing content for appropriate question types...")
                    self.question_types_guidance = self._analyze_content_types()
                if self.question_types_guidance:
                    self._log(f"  Recommended: {', '.join([t['name'] for t in self.question_types_guidance.values()])}")

                text_for_stage1 = self._select_relevant_chunks(count)
            else:
                text_for_stage1 = text

        all_questions = []
        self.stats["total_questions_in"] = count

        batches_needed = (count + batch_size - 1) // batch_size
        questions_generated = 0

        for batch_num in range(batches_needed):
            questions_in_batch = min(batch_size, count - questions_generated)

            self._log(f"\n--- Batch {batch_num + 1}/{batches_needed} ({questions_in_batch} questions) ---")

            # Combine rejected questions feedback with previously generated questions summary
            previous_summary = ""
            if all_questions:
                summaries = [f"- {q['question'][:80]}..." for q in all_questions[-5:]]
                previous_summary = "\n\nQuestions deja generees (evitez les doublons):\n" + "\n".join(summaries)
            
            # Add rejected questions feedback (from previous attempts) if available
            if rejected_questions_feedback:
                if previous_summary:
                    previous_summary = rejected_questions_feedback + "\n\n" + previous_summary
                else:
                    previous_summary = rejected_questions_feedback
                if batch_num == 0:  # Only log once on first batch
                    self._log("  Using feedback from rejected questions to improve quality")

            cores = self.stage1_generate_core(text_for_stage1, questions_in_batch, previous_summary)

            if not cores:
                self._log(f"  Batch {batch_num + 1} Stage 1 failed, skipping...")
                continue

            # Use combined Stage 2+3 (optimization #6)
            if parallel_stages and len(cores) > 1:
                self._log(f"  Processing {len(cores)} questions in parallel (Combined Stage 2+3)...")

                # Combined Stage 2+3: Generate distractors AND explanations together
                combined_results = {}
                with ThreadPoolExecutor(max_workers=max_workers) as executor:
                    futures = {
                        executor.submit(self.process_question_combined, core, questions_generated + i + 1):
                        questions_generated + i + 1
                        for i, core in enumerate(cores)
                    }

                    for future in as_completed(futures):
                        q_idx, assembled = future.result()
                        if assembled:
                            combined_results[q_idx] = assembled

                # Add assembled questions to list
                for q_idx in sorted(combined_results.keys()):
                    all_questions.append(combined_results[q_idx])
            else:
                # Sequential processing with combined Stage 2+3
                for i, core in enumerate(cores):
                    question_index = questions_generated + i + 1
                    self._log(f"\n  Processing question {question_index}...")

                    # Combined Stage 2+3
                    self._log(f"    Combined Stage 2+3: Generating distractors + explanation...")
                    combined_result = self.stage2_3_combined(core)
                    if not combined_result:
                        self._log(f"    Combined Stage 2+3 FAILED for question {question_index}")
                        continue

                    assembled = self.assemble_question_combined(core, combined_result, question_index)
                    all_questions.append(assembled)

            questions_generated += len(cores)

            if self.all_chunks and questions_generated < count:
                text_for_stage1 = self._select_relevant_chunks(count - questions_generated)

        self.stats["total_questions_out"] = len(all_questions)
        self._save_output(all_questions, "stage3_assembled")

        return all_questions

    def _save_output(self, questions: List[Dict], stage_name: str):
        """Save intermediate output to file."""
        output_file = self.output_dir / f"{stage_name}_questions.json"
        output_file.write_text(json.dumps({
            "questions": questions,
            "total": len(questions),
            "timestamp": datetime.now().isoformat(),
            "stats": self.stats,
            "api": "claude",
            "models": {
                "content_analysis": self.MODEL_HAIKU,
                "stage1": self.MODEL_OPUS,
                "stage2_3": self.MODEL_SONNET  # Combined stage
            }
        }, indent=2, ensure_ascii=False), encoding='utf-8')
        self._log(f"\nSaved {len(questions)} questions to {output_file}")

    def print_summary(self):
        """Print pipeline execution summary with cost estimates."""
        print(f"\n{'='*60}")
        print("PIPELINE SUMMARY (Claude API - Optimized)")
        print(f"{'='*60}")
        print(f"Questions requested: {self.stats['total_questions_in']}")
        print(f"Questions generated: {self.stats['total_questions_out']}")
        print(f"Success rate: {self.stats['total_questions_out']/max(1, self.stats['total_questions_in'])*100:.1f}%")

        print(f"\nStage Statistics:")
        print(f"  Content Analysis (Haiku): {self.stats['content_analysis']['success']} success")
        print(f"  Stage 1 (Opus): {self.stats['stage1']['success']} success, {self.stats['stage1']['failed']} failed")
        print(f"  Combined Stage 2+3 (Sonnet): {self.stats['stage2_3']['success']} success, {self.stats['stage2_3']['failed']} failed")

        print(f"\nToken Usage:")

        # Content Analysis (Haiku)
        ca_input = self.stats['content_analysis']['input_tokens']
        ca_output = self.stats['content_analysis']['output_tokens']
        print(f"  Content Analysis (Haiku): {ca_input:,} in, {ca_output:,} out")

        # Stage 1 (Opus)
        s1_input = self.stats['stage1']['input_tokens']
        s1_output = self.stats['stage1']['output_tokens']
        s1_cache_read = self.stats['stage1']['cache_read']
        s1_cache_write = self.stats['stage1']['cache_write']
        print(f"  Stage 1 (Opus): {s1_input:,} in, {s1_output:,} out", end="")
        if s1_cache_read or s1_cache_write:
            print(f" (cache: {s1_cache_read:,} read, {s1_cache_write:,} write)")
        else:
            print()

        # Combined Stage 2+3 (Sonnet)
        s23_input = self.stats['stage2_3']['input_tokens']
        s23_output = self.stats['stage2_3']['output_tokens']
        print(f"  Combined Stage 2+3 (Sonnet): {s23_input:,} in, {s23_output:,} out")

        # Cost estimates
        print(f"\nEstimated Cost:")

        # Haiku: $1/MTok in, $5/MTok out
        haiku_cost = (ca_input * 1 + ca_output * 5) / 1_000_000

        # Opus: $5/MTok in (or $0.50 cache read, $6.25 cache write), $25/MTok out
        opus_regular_in = s1_input - s1_cache_read - s1_cache_write
        opus_cost = (opus_regular_in * 5 + s1_cache_read * 0.50 + s1_cache_write * 6.25 + s1_output * 25) / 1_000_000

        # Sonnet: $3/MTok in, $15/MTok out
        sonnet_cost = (s23_input * 3 + s23_output * 15) / 1_000_000

        total_cost = haiku_cost + opus_cost + sonnet_cost

        print(f"  Haiku (analysis): ${haiku_cost:.4f}")
        print(f"  Opus (stage 1): ${opus_cost:.4f}")
        print(f"  Sonnet (combined 2+3): ${sonnet_cost:.4f}")
        print(f"  TOTAL: ${total_cost:.4f}")

    def get_content_analysis(self) -> Optional[Dict]:
        """Return the content analysis results for caching."""
        return self.question_types_guidance


def main():
    parser = argparse.ArgumentParser(description="Multi-Stage MCQ Generation Pipeline (Claude API - Optimized)")
    parser.add_argument("--input", required=True, help="Path to input text file or chunks directory")
    parser.add_argument("--count", type=int, required=True, help="Number of questions to generate")
    parser.add_argument("--output", default=".tmp/pipeline", help="Output directory")
    parser.add_argument("--batch-size", type=int, default=3, help="Questions per Stage 1 batch")
    parser.add_argument("--max-chunks", type=int, default=5, help="Max chunks per batch")
    parser.add_argument("--max-chunk-length", type=int, default=6000, help="Max characters per chunk (reduced for efficiency)")
    parser.add_argument("--parallel", action="store_true", default=True, help="Parallelize combined Stage 2+3")
    parser.add_argument("--max-workers", type=int, default=3, help="Max parallel workers")
    parser.add_argument("--quiet", action="store_true", help="Suppress verbose output")

    args = parser.parse_args()

    # Load API key
    api_key = os.getenv("CLAUDE_API_KEY")
    if not api_key:
        print("Error: CLAUDE_API_KEY not set", file=sys.stderr)
        sys.exit(1)

    # Load input
    input_path = Path(args.input)
    if input_path.is_file():
        text = input_path.read_text(encoding='utf-8')
    elif input_path.is_dir():
        text = str(input_path)
    else:
        print(f"Error: Input path not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    # Run pipeline
    pipeline = MultiStagePipelineClaude(
        api_key=api_key,
        output_dir=args.output,
        verbose=not args.quiet,
        max_chunks_per_batch=args.max_chunks,
        max_chunk_length=args.max_chunk_length
    )

    questions = pipeline.run_pipeline(
        text,
        args.count,
        args.batch_size,
        parallel_stages=args.parallel,
        max_workers=args.max_workers
    )

    pipeline.print_summary()

    if not questions:
        print("\nNo questions generated!", file=sys.stderr)
        sys.exit(1)

    print(f"\n[OK] Pipeline complete. Output in {args.output}/")
    print(f"Next step: Run stage4_normalize.py then validate_mcq_ai.py")


if __name__ == "__main__":
    main()
