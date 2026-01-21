#!/usr/bin/env python3
"""
Multi-Stage MCQ Generation Pipeline using Chat Completions API with file retrieval.

This version uses Chat Completions API (supports gpt-5-mini) and retrieves file content
from uploaded OpenAI files using the Files API. This gives us:
- gpt-5-mini support (cheaper, better quality)
- No local PDF extraction needed
- Token savings by retrieving only relevant content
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
    from openai import OpenAI
except ImportError:
    print("Error: openai not installed. Install with: pip install openai")
    sys.exit(1)


class MultiStagePipelineFiles:
    """Orchestrates the multi-stage MCQ generation process using Chat Completions API with file retrieval."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-5-mini",
        content_analysis_model: str = "gpt-5-nano",
        prompts_dir: str = "prompts",
        output_dir: str = ".tmp/pipeline",
        verbose: bool = True,
        max_chunks_per_batch: int = 5,
        max_chunk_length: int = 8000
    ):
        self.client = OpenAI(api_key=api_key)
        self.model = model
        self.content_analysis_model = content_analysis_model
        self.prompts_dir = Path(prompts_dir)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.verbose = verbose
        self.max_chunks_per_batch = max_chunks_per_batch
        self.max_chunk_length = max_chunk_length
        
        # Load prompt templates
        self.prompts = self._load_prompts()
        
        # Cache for retrieved file content
        self.file_content_cache = {}  # file_id -> content
        
        # Statistics tracking
        self.stats = {
            "stage1": {"success": 0, "failed": 0, "tokens": 0},
            "stage2": {"success": 0, "failed": 0, "tokens": 0},
            "stage3": {"success": 0, "failed": 0, "tokens": 0},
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
        }
        for stage, filename in prompt_files.items():
            filepath = self.prompts_dir / filename
            if filepath.exists():
                prompts[stage] = filepath.read_text(encoding='utf-8')
            else:
                print(f"Warning: Prompt file not found: {filepath}")
                prompts[stage] = None
        return prompts

    def _log(self, message: str):
        """Log a message if verbose mode is enabled."""
        if self.verbose:
            print(message)

    def _retrieve_file_content(self, file_id: str) -> str:
        """
        Retrieve file content from OpenAI Files API.
        Uses cache to avoid repeated API calls.
        """
        if file_id in self.file_content_cache:
            return self.file_content_cache[file_id]
        
        self._log(f"  Retrieving file content for {file_id[:8]}...")
        try:
            # Retrieve file content
            file_content = self.client.files.retrieve_content(file_id)
            self.file_content_cache[file_id] = file_content
            self._log(f"  Retrieved {len(file_content)} characters")
            return file_content
        except Exception as e:
            self._log(f"  ERROR retrieving file content: {e}")
            raise

    def _chunk_text(self, text: str) -> List[str]:
        """
        Chunk text into manageable pieces for smart selection.
        Similar to the original pipeline's chunking logic.
        """
        # Try to split by section markers first
        chunks = text.split("\n\n---\n\n")
        if len(chunks) == 1:
            # No section markers, create chunks of max_chunk_length
            chunk_size = self.max_chunk_length
            chunks = [text[i:i+chunk_size] for i in range(0, len(text), chunk_size)]
        
        return chunks

    def _select_relevant_chunks(self, chunks: List[str], count: int) -> str:
        """
        Select relevant chunks for question generation.
        Strategy: Rotate through chunks to ensure coverage.
        """
        if not chunks:
            return ""
        
        # Initialize chunk usage tracking if needed
        if not hasattr(self, 'chunk_usage'):
            self.chunk_usage = [0] * len(chunks)
        
        # Select chunks: prioritize less-used ones, but limit total
        selected_indices = []
        for _ in range(min(count, self.max_chunks_per_batch)):
            # Find chunk with least usage
            min_usage = min(self.chunk_usage)
            least_used_idx = self.chunk_usage.index(min_usage)
            if least_used_idx not in selected_indices:
                selected_indices.append(least_used_idx)
                self.chunk_usage[least_used_idx] += 1
        
        # Truncate chunks if too long
        selected_chunks = []
        for idx in selected_indices:
            chunk = chunks[idx]
            if len(chunk) > self.max_chunk_length:
                # Take first and last parts for context
                chunk = chunk[:self.max_chunk_length//2] + "\n[...]\n" + chunk[-self.max_chunk_length//2:]
            selected_chunks.append(chunk)
        
        return "\n\n---\n\n".join(selected_chunks)

    def _call_api(
        self,
        prompt: str,
        system_message: str,
        temperature: float = 0.7,
        max_retries: int = 3,
        model: Optional[str] = None
    ) -> Tuple[Optional[Dict], Dict]:
        """Call the OpenAI Chat Completions API with retry logic."""
        model_to_use = model if model is not None else self.model
        
        for attempt in range(max_retries):
            try:
                # Build API call parameters
                api_params = {
                    "model": model_to_use,
                    "messages": [
                        {"role": "system", "content": system_message},
                        {"role": "user", "content": prompt}
                    ],
                    "response_format": {"type": "json_object"}
                }

                # Only add temperature for models that support it
                if not model_to_use.startswith("gpt-5"):
                    api_params["temperature"] = temperature

                response = self.client.chat.completions.create(**api_params)

                content = response.choices[0].message.content
                result = json.loads(content)

                token_usage = {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                }

                return result, token_usage

            except json.JSONDecodeError as e:
                self._log(f"  JSON parse error (attempt {attempt + 1}): {e}")
                if attempt == max_retries - 1:
                    return None, {"error": str(e)}

            except Exception as e:
                self._log(f"  API error (attempt {attempt + 1}): {e}")
                if attempt == max_retries - 1:
                    return None, {"error": str(e)}
                time.sleep(2 ** attempt)  # Exponential backoff

        return None, {"error": "Max retries exceeded"}

    def stage1_generate_core(
        self,
        file_id: str,
        count: int,
        previous_questions: str = "",
        question_types_guidance: str = ""
    ) -> List[Dict]:
        """
        Stage 1: Generate core questions with correct answers only.
        Retrieves file content and uses it in the prompt.
        """
        self._log(f"\n{'='*60}")
        self._log("STAGE 1: Core Question Generation")
        self._log(f"{'='*60}")

        if not self.prompts.get("stage1"):
            raise ValueError("Stage 1 prompt not loaded")

        # Retrieve file content
        file_content = self._retrieve_file_content(file_id)
        
        # Chunk the content for smart selection
        chunks = self._chunk_text(file_content)
        self._log(f"  File content chunked into {len(chunks)} chunks")
        
        # Select relevant chunks
        selected_text = self._select_relevant_chunks(chunks, count)
        
        # Format question types guidance if available
        if question_types_guidance:
            guidance_text = question_types_guidance
        else:
            guidance_text = ""

        # Format prompt with file content
        prompt = self.prompts["stage1"].format(
            text=selected_text,
            count=count,
            previous_questions=previous_questions,
            question_types_guidance=guidance_text
        )

        system_msg = (
            "Vous êtes un expert dans la création de questions à choix multiples "
            "pour les examens de finance réglementaire canadienne. "
            "Répondez uniquement en JSON valide."
        )

        result, tokens = self._call_api(prompt, system_msg, temperature=0.7)

        if result and "questions" in result:
            questions = result["questions"]
            self.stats["stage1"]["success"] += len(questions)
            self.stats["stage1"]["tokens"] += tokens.get("total_tokens", 0)
            self._log(f"  Generated {len(questions)} core questions")
            return questions
        else:
            self.stats["stage1"]["failed"] += count
            error_info = tokens.get("error", "Unknown error")
            self._log(f"  Failed to generate questions: {error_info}")
            return []

    def stage2_generate_distractors(self, question: Dict) -> Dict:
        """
        Stage 2: Generate 3 high-quality distractors for a question.
        """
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
            "Vous êtes un expert en conception de distracteurs pour examens. "
            "Créez des distracteurs 'presque corrects' - plausibles mais incorrects. "
            "Répondez uniquement en JSON valide."
        )

        result, tokens = self._call_api(prompt, system_msg, temperature=0.6)

        if result and "distractors" in result:
            self.stats["stage2"]["success"] += 1
            self.stats["stage2"]["tokens"] += tokens.get("total_tokens", 0)
            return result
        else:
            self.stats["stage2"]["failed"] += 1
            return {"distractors": [], "error": tokens}

    def stage3_generate_explanation(self, assembled_question: Dict) -> Dict:
        """
        Stage 3: Generate pedagogical explanation for the complete question.
        """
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
            "Vous êtes un expert en pédagogie pour examens de finance. "
            "Rédigez des explications claires et éducatives. "
            "Répondez uniquement en JSON valide."
        )

        result, tokens = self._call_api(prompt, system_msg, temperature=0.5)

        if result and "explanation" in result:
            self.stats["stage3"]["success"] += 1
            self.stats["stage3"]["tokens"] += tokens.get("total_tokens", 0)

            # Post-process: ensure explanation starts with correct letter
            explanation = result["explanation"]
            if isinstance(explanation, str):
                wrong_starts = [
                    "B est correcte", "C est correcte", "D est correcte",
                    "B est correct", "C est correct", "D est correct"
                ]
                for wrong in wrong_starts:
                    if explanation.startswith(wrong):
                        explanation = "A est correcte" + explanation[len(wrong):]
                        break
                result["explanation"] = explanation

            return result
        else:
            self.stats["stage3"]["failed"] += 1
            return {"explanation": "", "error": tokens}

    def assemble_question(
        self,
        core: Dict,
        distractors: Dict,
        question_index: int
    ) -> Dict:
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
            }
        }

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
        file_id: str,
        count: int,
        batch_size: int = 3,
        parallel_stages: bool = True,
        max_workers: int = 3
    ) -> List[Dict]:
        """
        Run the complete multi-stage pipeline using file_id.
        
        Args:
            file_id: OpenAI file_id for the chapter
            count: Number of questions to generate
            batch_size: Questions per Stage 1 batch
            parallel_stages: If True, parallelize Stages 2 and 3
            max_workers: Max parallel workers for Stages 2/3
        """
        self._log(f"\n{'='*60}")
        self._log("MULTI-STAGE MCQ GENERATION PIPELINE (Chat Completions + File Retrieval)")
        self._log(f"{'='*60}")
        self._log(f"File ID: {file_id}")
        self._log(f"Target: {count} questions")
        self._log(f"Model: {self.model}")
        self._log(f"Batch size: {batch_size}")
        self._log(f"Parallel stages: {parallel_stages}")

        all_questions = []
        self.stats["total_questions_in"] = count

        # Process in batches
        batches_needed = (count + batch_size - 1) // batch_size
        questions_generated = 0

        for batch_num in range(batches_needed):
            questions_in_batch = min(batch_size, count - questions_generated)

            self._log(f"\n--- Batch {batch_num + 1}/{batches_needed} ({questions_in_batch} questions) ---")

            # Prepare previous questions summary
            previous_summary = ""
            if all_questions:
                summaries = [f"- {q['question'][:80]}..." for q in all_questions[-5:]]
                previous_summary = "\n\nQuestions déjà générées (évitez les doublons):\n" + "\n".join(summaries)

            # Stage 1: Generate core questions
            cores = self.stage1_generate_core(
                file_id, questions_in_batch, previous_summary, ""
            )

            if not cores:
                self._log(f"  Batch {batch_num + 1} Stage 1 failed, skipping...")
                continue

            # Process each core question through Stages 2 and 3
            if parallel_stages and len(cores) > 1:
                self._log(f"  Processing {len(cores)} questions in parallel (Stages 2 & 3)...")
                
                # Stage 2: Generate distractors in parallel
                stage2_results = {}
                with ThreadPoolExecutor(max_workers=max_workers) as executor:
                    futures = {
                        executor.submit(self.process_question_stage2, core, questions_generated + i + 1): 
                        questions_generated + i + 1
                        for i, core in enumerate(cores)
                    }
                    
                    for future in as_completed(futures):
                        q_idx, result = future.result()
                        if result:
                            stage2_results[q_idx] = result
                
                # Assemble questions from Stage 2 results
                assembled_questions = {}
                for q_idx, result in stage2_results.items():
                    assembled = self.assemble_question(
                        result["core"], 
                        result["distractors"], 
                        q_idx
                    )
                    assembled_questions[q_idx] = assembled
                
                # Stage 3: Generate explanations in parallel
                stage3_results = {}
                with ThreadPoolExecutor(max_workers=max_workers) as executor:
                    futures = {
                        executor.submit(self.process_question_stage3, assembled, q_idx):
                        q_idx
                        for q_idx, assembled in assembled_questions.items()
                    }
                    
                    for future in as_completed(futures):
                        q_idx, explanation = future.result()
                        if explanation:
                            stage3_results[q_idx] = explanation
                
                # Finalize questions
                for q_idx in sorted(assembled_questions.keys()):
                    assembled = assembled_questions[q_idx]
                    explanation = stage3_results.get(q_idx)
                    if explanation:
                        assembled["explanation"] = explanation
                        assembled["pipeline_metadata"]["stage3_complete"] = True
                    else:
                        assembled["explanation"] = assembled.get("concept_tested", "")
                        assembled["pipeline_metadata"]["stage3_complete"] = False
                    
                    all_questions.append(assembled)
            else:
                # Sequential processing
                for i, core in enumerate(cores):
                    question_index = questions_generated + i + 1
                    
                    # Stage 2
                    distractors = self.stage2_generate_distractors(core)
                    if not distractors.get("distractors"):
                        continue
                    
                    # Assemble
                    assembled = self.assemble_question(core, distractors, question_index)
                    
                    # Stage 3
                    explanation_result = self.stage3_generate_explanation(assembled)
                    if explanation_result.get("explanation"):
                        assembled["explanation"] = explanation_result["explanation"]
                        assembled["pipeline_metadata"]["stage3_complete"] = True
                    else:
                        assembled["explanation"] = core.get("justification", "")
                        assembled["pipeline_metadata"]["stage3_complete"] = False
                    
                    all_questions.append(assembled)

            questions_generated += len(cores)

        self.stats["total_questions_out"] = len(all_questions)

        # Save intermediate output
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
        }, indent=2, ensure_ascii=False), encoding='utf-8')
        self._log(f"\nSaved {len(questions)} questions to {output_file}")

    def print_summary(self):
        """Print pipeline execution summary."""
        print(f"\n{'='*60}")
        print("PIPELINE SUMMARY")
        print(f"{'='*60}")
        print(f"Questions requested: {self.stats['total_questions_in']}")
        print(f"Questions generated: {self.stats['total_questions_out']}")
        print(f"Success rate: {self.stats['total_questions_out']/max(1, self.stats['total_questions_in'])*100:.1f}%")
        print(f"\nStage Statistics:")
        print(f"  Stage 1 (Core): {self.stats['stage1']['success']} success, {self.stats['stage1']['failed']} failed")
        print(f"  Stage 2 (Distractors): {self.stats['stage2']['success']} success, {self.stats['stage2']['failed']} failed")
        print(f"  Stage 3 (Explanations): {self.stats['stage3']['success']} success, {self.stats['stage3']['failed']} failed")
        print(f"\nToken Usage:")
        total_tokens = sum(self.stats[s]['tokens'] for s in ['stage1', 'stage2', 'stage3'])
        print(f"  Total: {total_tokens:,} tokens")
        print(f"  Stage 1: {self.stats['stage1']['tokens']:,}")
        print(f"  Stage 2: {self.stats['stage2']['tokens']:,}")
        print(f"  Stage 3: {self.stats['stage3']['tokens']:,}")


def main():
    parser = argparse.ArgumentParser(description="Multi-Stage MCQ Generation Pipeline (Chat Completions + File Retrieval)")
    parser.add_argument("--file-id", required=True, help="OpenAI file_id for the chapter")
    parser.add_argument("--count", type=int, required=True, help="Number of questions to generate")
    parser.add_argument("--output", default=".tmp/pipeline", help="Output directory")
    parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use")
    parser.add_argument("--batch-size", type=int, default=3, help="Questions per Stage 1 batch")
    parser.add_argument("--parallel", action="store_true", default=True, help="Parallelize Stages 2 and 3")
    parser.add_argument("--max-workers", type=int, default=3, help="Max parallel workers for Stages 2/3")
    parser.add_argument("--max-chunks", type=int, default=5, help="Max chunks to send per batch")
    parser.add_argument("--max-chunk-length", type=int, default=8000, help="Max characters per chunk")
    parser.add_argument("--quiet", action="store_true", help="Suppress verbose output")

    args = parser.parse_args()

    # Check for existing lock file (prevent concurrent runs)
    try:
        from core.execution.common.lock_file import LockFile
        output_dir = Path(args.output)
        lock = LockFile(
            lock_path=output_dir / '.multistage_pipeline_files.lock',
            script_name='multistage_pipeline_files.py',
            context={'file_id': args.file_id, 'count': args.count}
        )
        
        if not lock.acquire():
            print("\n" + "=" * 70, file=sys.stderr)
            print("ERROR: Script is already running!", file=sys.stderr)
            print("=" * 70, file=sys.stderr)
            print(lock.error_message, file=sys.stderr)
            print("\nExiting to prevent duplicate API calls and costs.", file=sys.stderr)
            sys.exit(1)
        
        if not args.quiet:
            print(f"Lock file created: {lock.lock_path}")
    except ImportError:
        # Lock file utility not available - continue without lock
        pass

    # Load API key
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("Error: OPENAI_API_KEY not set", file=sys.stderr)
        sys.exit(1)

    # Run pipeline
    pipeline = MultiStagePipelineFiles(
        api_key=api_key,
        model=args.model,
        output_dir=args.output,
        verbose=not args.quiet,
        max_chunks_per_batch=args.max_chunks,
        max_chunk_length=args.max_chunk_length
    )

    questions = pipeline.run_pipeline(
        args.file_id,
        args.count,
        args.batch_size,
        parallel_stages=args.parallel,
        max_workers=args.max_workers
    )

    # Print summary
    pipeline.print_summary()

    if not questions:
        print("\nNo questions generated!", file=sys.stderr)
        sys.exit(1)

    print(f"\n[OK] Pipeline complete. Output in {args.output}/")
    print(f"Next step: Run stage4_normalize.py then validate_mcq_ai.py")


if __name__ == "__main__":
    main()
