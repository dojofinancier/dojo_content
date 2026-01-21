#!/usr/bin/env python3
"""
Multi-Stage MCQ Generation Pipeline using Assistants API with file_search.

This version uses OpenAI Assistants API instead of Chat Completions API.
Chapters are referenced by file_id, and the assistant uses file_search to retrieve relevant content.

Stage 1: Core Question Draft - Generate question + correct answer only
Stage 2: Distractor Generation - Create 3 high-quality distractors
Stage 3: Explanation Enhancement - Write pedagogical explanations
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


class MultiStagePipelineAssistants:
    """Orchestrates the multi-stage MCQ generation process using Assistants API."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o",  # gpt-5-mini not supported by Assistants API, use gpt-4o or gpt-4-turbo
        content_analysis_model: str = "gpt-5-nano",
        prompts_dir: str = "prompts",
        output_dir: str = ".tmp/pipeline",
        verbose: bool = True,
        vector_store_id: Optional[str] = None
    ):
        self.client = OpenAI(api_key=api_key)
        self.model = model
        self.content_analysis_model = content_analysis_model
        self.prompts_dir = Path(prompts_dir)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.verbose = verbose
        self.vector_store_id = vector_store_id
        
        # Load prompt templates
        self.prompts = self._load_prompts()
        
        # Track assistants (reuse for efficiency)
        self.assistants = {}  # stage -> assistant_id
        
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

    def _get_or_create_vector_store(self, file_id: str) -> str:
        """
        Get or create a vector store for a file.
        Reuses vector stores to avoid creating too many.
        Uses REST API as workaround for SDK limitation.
        """
        if not hasattr(self, '_vector_stores'):
            self._vector_stores = {}  # file_id -> vector_store_id
        
        if file_id in self._vector_stores:
            return self._vector_stores[file_id]
        
        # Create vector store using REST API (SDK doesn't expose vector_stores)
        self._log(f"  Creating vector store for file {file_id[:8]}...")
        try:
            import sys
            from pathlib import Path
            core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))
            from vector_store_helper import create_vector_store, wait_for_vector_store_ready
            
            vector_store = create_vector_store(
                name=f"MCQ Chapter - {file_id[:8]}",
                file_ids=[file_id]
            )
            vector_store_id = vector_store['id']
            
            # Poll until file is processed
            self._log(f"  Waiting for vector store to be ready...")
            vs = wait_for_vector_store_ready(vector_store_id, max_wait=300)
            
            file_counts = vs.get('file_counts', {})
            completed = file_counts.get('completed', 0)
            self._log(f"  Vector store ready: {vector_store_id} ({completed} files processed)")
            
            self._vector_stores[file_id] = vector_store_id
            return vector_store_id
        except ImportError:
            # Fallback: try SDK method if available
            if hasattr(self.client.beta, 'vector_stores'):
                vector_store = self.client.beta.vector_stores.create(
                    name=f"MCQ Chapter - {file_id[:8]}",
                    file_ids=[file_id]
                )
                # Poll until ready
                max_wait = 300
                waited = 0
                while True:
                    vs = self.client.beta.vector_stores.retrieve(vector_store.id)
                    in_progress = vs.file_counts.in_progress if hasattr(vs.file_counts, 'in_progress') else 0
                    if in_progress == 0:
                        break
                    if waited > max_wait:
                        self._log(f"  WARNING: Vector store processing timeout")
                        break
                    time.sleep(2)
                    waited += 2
                self._vector_stores[file_id] = vector_store.id
                return vector_store.id
            else:
                raise RuntimeError("vector_stores not available in SDK and REST API helper failed")
        except Exception as e:
            self._log(f"  ERROR creating vector store: {e}")
            import traceback
            self._log(f"  Traceback: {traceback.format_exc()}")
            raise

    def _get_or_create_assistant(self, stage: str, file_id: str, instructions: str) -> str:
        """
        Get or create an assistant for a specific stage.
        Reuses assistants to avoid creating too many.
        """
        cache_key = f"{stage}_{file_id}"
        if cache_key in self.assistants:
            return self.assistants[cache_key]
        
        # Get or create vector store for this file
        if self.vector_store_id:
            # Use provided shared vector store
            vector_store_id = self.vector_store_id
        else:
            # Create vector store for this specific file
            vector_store_id = self._get_or_create_vector_store(file_id)
        
        # Create assistant with file_search tool
        tool_resources = {
            "file_search": {
                "vector_store_ids": [vector_store_id]
            }
        }
        
        assistant = self.client.beta.assistants.create(
            name=f"MCQ Generator {stage} - {file_id[:8]}",
            instructions=instructions,
            model=self.model,
            tools=[{"type": "file_search"}],
            tool_resources=tool_resources
        )
        
        self.assistants[cache_key] = assistant.id
        return assistant.id

    def _call_assistant_api(
        self,
        prompt: str,
        system_instructions: str,
        file_id: str,
        stage: str,
        max_retries: int = 3
    ) -> Tuple[Optional[Dict], Dict]:
        """
        Call Assistants API using threads and runs.
        
        Args:
            prompt: User prompt
            system_instructions: System instructions for assistant
            file_id: File ID to reference (assistant will use file_search)
            stage: Stage name (for assistant caching)
            max_retries: Maximum retry attempts
        """
        for attempt in range(max_retries):
            try:
                # Get or create assistant
                assistant_id = self._get_or_create_assistant(stage, file_id, system_instructions)
                
                # Create thread with message
                # Note: We reference the file in the prompt, and assistant will use file_search
                thread = self.client.beta.threads.create(
                    messages=[{
                        "role": "user",
                        "content": prompt
                    }]
                )
                
                # Create run
                run = self.client.beta.threads.runs.create(
                    thread_id=thread.id,
                    assistant_id=assistant_id
                )
                
                # Poll for completion
                max_wait = 120  # 2 minutes max per run
                waited = 0
                while run.status in ['queued', 'in_progress']:
                    time.sleep(2)
                    waited += 2
                    run = self.client.beta.threads.runs.retrieve(
                        thread_id=thread.id,
                        run_id=run.id
                    )
                    if waited > max_wait:
                        self._log(f"  WARNING: Run timeout after {max_wait}s, status: {run.status}")
                        break
                
                if run.status == 'completed':
                    # Retrieve messages
                    messages = self.client.beta.threads.messages.list(thread_id=thread.id)
                    
                    # Get assistant's response (first message)
                    assistant_message = None
                    for message in messages.data:
                        if message.role == 'assistant':
                            assistant_message = message
                            break
                    
                    if not assistant_message:
                        self._log(f"  No assistant message found (attempt {attempt + 1})")
                        if attempt == max_retries - 1:
                            return None, {"error": "No assistant message in response"}
                        continue
                    
                    if assistant_message.content:
                        # Extract text content
                        content_text = ""
                        for content_block in assistant_message.content:
                            if content_block.type == 'text':
                                content_text = content_block.text.value
                                break
                        
                        if not content_text:
                            self._log(f"  No text content in assistant message (attempt {attempt + 1})")
                            if attempt == max_retries - 1:
                                return None, {"error": "No text content in assistant response"}
                            continue
                        
                        # Parse JSON response
                        try:
                            result = json.loads(content_text)
                            
                            # Get token usage from run (if available)
                            token_usage = {}
                            if hasattr(run, 'usage') and run.usage:
                                token_usage = {
                                    "prompt_tokens": run.usage.prompt_tokens if hasattr(run.usage, 'prompt_tokens') else 0,
                                    "completion_tokens": run.usage.completion_tokens if hasattr(run.usage, 'completion_tokens') else 0,
                                    "total_tokens": run.usage.total_tokens if hasattr(run.usage, 'total_tokens') else 0,
                                }
                            else:
                                token_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
                            
                            return result, token_usage
                        except json.JSONDecodeError as e:
                            self._log(f"  JSON parse error (attempt {attempt + 1}): {e}")
                            self._log(f"  Raw response (first 500 chars): {content_text[:500]}")
                            if attempt == max_retries - 1:
                                return None, {"error": f"JSON parse error: {e}", "raw_response": content_text[:1000]}
                    else:
                        self._log(f"  Assistant message has no content (attempt {attempt + 1})")
                        if attempt == max_retries - 1:
                            return None, {"error": "Assistant message has no content"}
                elif run.status == 'failed':
                    # Extract error message properly
                    error_msg = 'Unknown error'
                    if hasattr(run, 'last_error') and run.last_error:
                        if isinstance(run.last_error, dict):
                            error_msg = run.last_error.get('message', 'Unknown error')
                        else:
                            error_msg = str(run.last_error)
                    self._log(f"  Run failed (attempt {attempt + 1}): {error_msg}")
                    if attempt == max_retries - 1:
                        return None, {"error": error_msg, "run_status": "failed"}
                elif run.status == 'requires_action':
                    self._log(f"  Run requires action (attempt {attempt + 1}) - assistant is using file_search")
                    # For file_search, the tool runs automatically and we don't need to submit outputs
                    # We just need to wait for it to complete
                    # Continue polling - the status will change to 'in_progress' or 'completed' after tool execution
                    time.sleep(2)
                    continue
                else:
                    self._log(f"  Run status: {run.status} (attempt {attempt + 1})")
                    if attempt == max_retries - 1:
                        return None, {"error": f"Run status: {run.status}", "run_status": run.status}
                
                # Wait before retry
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)
                    
            except Exception as e:
                error_details = str(e)
                import traceback
                tb = traceback.format_exc()
                self._log(f"  API error (attempt {attempt + 1}): {error_details}")
                if self.verbose and attempt == max_retries - 1:
                    self._log(f"  Full traceback:\n{tb}")
                if attempt == max_retries - 1:
                    return None, {"error": error_details, "traceback": tb}
                time.sleep(2 ** attempt)
        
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
        Uses file_search to retrieve relevant content from uploaded chapter.
        """
        self._log(f"\n{'='*60}")
        self._log("STAGE 1: Core Question Generation")
        self._log(f"{'='*60}")

        if not self.prompts.get("stage1"):
            raise ValueError("Stage 1 prompt not loaded")

        # Modify prompt to reference file and instruct to use file_search
        # Remove {text} placeholder and add file_search instructions
        base_prompt = self.prompts["stage1"]
        
        # Replace {text} with instructions to use file_search
        file_search_instruction = f"""
## Instructions pour l'utilisation du fichier source

**CRITIQUE:** Le contenu du chapitre est disponible via l'outil file_search. Vous DEVEZ utiliser file_search pour accéder au contenu avant de générer les questions.

**ÉTAPES OBLIGATOIRES:**
1. Utilisez l'outil file_search pour rechercher le contenu du chapitre sur l'investissement et la gestion de patrimoine
2. Lisez le contenu récupéré pour comprendre les concepts, règles, et exemples
3. Générez les questions basées UNIQUEMENT sur le contenu récupéré via file_search
4. Assurez-vous que chaque question est basée sur le contenu réel du chapitre

**IMPORTANT:** 
- N'essayez PAS de générer des questions sans utiliser file_search d'abord
- Le contenu est dans la base de connaissances accessible via file_search
- Utilisez file_search avec des termes comme "gestion de portefeuille", "allocation d'actifs", "REER", "CELI", etc.
- Basez toutes vos questions sur le contenu récupéré
"""
        
        # Remove {text} placeholder and add file_search instruction
        prompt = base_prompt.replace("{text}", file_search_instruction)
        prompt = prompt.format(
            count=count,
            previous_questions=previous_questions,
            question_types_guidance=question_types_guidance
        )

        system_msg = (
            "Vous êtes un expert dans la création de questions à choix multiples "
            "pour les examens de finance réglementaire canadienne (NEGP). "
            "Vous avez accès à un chapitre via l'outil file_search. "
            "Vous DEVEZ utiliser file_search pour récupérer le contenu du chapitre AVANT de générer les questions. "
            "Ne générez JAMAIS de questions sans d'abord utiliser file_search pour accéder au contenu. "
            "Répondez uniquement en JSON valide avec le format exact demandé."
        )

        result, tokens = self._call_assistant_api(
            prompt, system_msg, file_id, "stage1"
        )

        if result and "questions" in result:
            questions = result["questions"]
            self.stats["stage1"]["success"] += len(questions)
            self.stats["stage1"]["tokens"] += tokens.get("total_tokens", 0)
            self._log(f"  Generated {len(questions)} core questions")
            return questions
        else:
            self.stats["stage1"]["failed"] += count
            error_info = tokens.get("error", "Unknown error")
            run_status = tokens.get("run_status", "")
            self._log(f"  Failed to generate questions: {error_info}")
            if run_status:
                self._log(f"    Run status: {run_status}")
            return []

    def stage2_generate_distractors(self, question: Dict, file_id: str) -> Dict:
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

        result, tokens = self._call_assistant_api(
            prompt, system_msg, file_id, "stage2"
        )

        if result and "distractors" in result:
            self.stats["stage2"]["success"] += 1
            self.stats["stage2"]["tokens"] += tokens.get("total_tokens", 0)
            return result
        else:
            self.stats["stage2"]["failed"] += 1
            return {"distractors": [], "error": tokens}

    def stage3_generate_explanation(self, assembled_question: Dict, file_id: str) -> Dict:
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

        result, tokens = self._call_assistant_api(
            prompt, system_msg, file_id, "stage3"
        )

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

    def process_question_stage2(self, core: Dict, question_index: int, file_id: str) -> Tuple[int, Optional[Dict]]:
        """Process Stage 2 only (for parallelization)."""
        distractors = self.stage2_generate_distractors(core, file_id)
        if not distractors.get("distractors"):
            return question_index, None
        return question_index, {"core": core, "distractors": distractors}

    def process_question_stage3(self, assembled: Dict, question_index: int, file_id: str) -> Tuple[int, Optional[str]]:
        """Process Stage 3 only (for parallelization)."""
        explanation_result = self.stage3_generate_explanation(assembled, file_id)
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
        self._log("MULTI-STAGE MCQ GENERATION PIPELINE (Assistants API)")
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
            # Note: question_types_guidance is empty for now (can be added later)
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
                        executor.submit(self.process_question_stage2, core, questions_generated + i + 1, file_id): 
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
                        executor.submit(self.process_question_stage3, assembled, q_idx, file_id):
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
                    distractors = self.stage2_generate_distractors(core, file_id)
                    if not distractors.get("distractors"):
                        continue
                    
                    # Assemble
                    assembled = self.assemble_question(core, distractors, question_index)
                    
                    # Stage 3
                    explanation_result = self.stage3_generate_explanation(assembled, file_id)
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
    parser = argparse.ArgumentParser(description="Multi-Stage MCQ Generation Pipeline (Assistants API)")
    parser.add_argument("--file-id", required=True, help="OpenAI file_id for the chapter")
    parser.add_argument("--count", type=int, required=True, help="Number of questions to generate")
    parser.add_argument("--output", default=".tmp/pipeline", help="Output directory")
    parser.add_argument("--model", default="gpt-4o", help="OpenAI model to use (gpt-4o or gpt-4-turbo - gpt-5-mini not supported by Assistants API)")
    parser.add_argument("--batch-size", type=int, default=3, help="Questions per Stage 1 batch")
    parser.add_argument("--parallel", action="store_true", default=True, help="Parallelize Stages 2 and 3")
    parser.add_argument("--max-workers", type=int, default=3, help="Max parallel workers for Stages 2/3")
    parser.add_argument("--vector-store-id", help="Optional vector store ID (if files are in vector store)")
    parser.add_argument("--quiet", action="store_true", help="Suppress verbose output")

    args = parser.parse_args()

    # Check for existing lock file (prevent concurrent runs)
    try:
        from core.execution.common.lock_file import LockFile
        output_dir = Path(args.output)
        lock = LockFile(
            lock_path=output_dir / '.multistage_pipeline_assistants.lock',
            script_name='multistage_pipeline_assistants.py',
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
    pipeline = MultiStagePipelineAssistants(
        api_key=api_key,
        model=args.model,
        output_dir=args.output,
        verbose=not args.quiet,
        vector_store_id=args.vector_store_id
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
