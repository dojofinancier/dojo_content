#!/usr/bin/env python3
"""
Multi-Stage MCQ Generation Pipeline

Stage 1: Core Question Draft - Generate question + correct answer only
Stage 2: Distractor Generation - Create 3 high-quality distractors
Stage 3: Explanation Enhancement - Write pedagogical explanations
Stage 4: Format Normalization - Equalize lengths, randomize positions
Stage 5: AI Validation - Quality control (existing validator)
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


class MultiStagePipeline:
    """Orchestrates the multi-stage MCQ generation process."""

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
        
        # Track chunk usage for smart selection
        self.chunk_usage = []
        self.all_chunks = []
        self.question_types_guidance = None  # Will be set after content analysis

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

    def _call_api(
        self,
        prompt: str,
        system_message: str,
        temperature: float = 0.7,
        max_retries: int = 3,
        model: Optional[str] = None
    ) -> Tuple[Optional[Dict], Dict]:
        """Call the OpenAI API with retry logic."""
        # Use provided model or default to self.model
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
                # gpt-5-mini and similar models may not support temperature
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

    def _select_relevant_chunks(self, count: int) -> str:
        """
        Select relevant chunks for question generation.
        Strategy: Rotate through chunks to ensure coverage, but limit to max_chunks_per_batch.
        """
        if not self.all_chunks:
            return ""
        
        # Initialize chunk usage tracking if needed
        if len(self.chunk_usage) != len(self.all_chunks):
            self.chunk_usage = [0] * len(self.all_chunks)
        
        # Select chunks: prioritize less-used ones, but limit total
        selected_indices = []
        for _ in range(min(count, self.max_chunks_per_batch)):
            # Find chunk with least usage
            min_usage = min(self.chunk_usage)
            least_used_idx = self.chunk_usage.index(min_usage)
            if least_used_idx not in selected_indices:
                selected_indices.append(least_used_idx)
                self.chunk_usage[least_used_idx] += 1
        
        # If we need more chunks, add adjacent ones
        if len(selected_indices) < self.max_chunks_per_batch and len(self.all_chunks) > len(selected_indices):
            # Add chunks adjacent to selected ones for context
            expanded_indices = set(selected_indices)
            for idx in selected_indices:
                if idx > 0 and len(expanded_indices) < self.max_chunks_per_batch:
                    expanded_indices.add(idx - 1)
                if idx < len(self.all_chunks) - 1 and len(expanded_indices) < self.max_chunks_per_batch:
                    expanded_indices.add(idx + 1)
            selected_indices = sorted(expanded_indices)
        
        # Truncate chunks if too long
        selected_chunks = []
        for idx in selected_indices:
            chunk = self.all_chunks[idx]
            if len(chunk) > self.max_chunk_length:
                # Take first and last parts for context
                chunk = chunk[:self.max_chunk_length//2] + "\n[...]\n" + chunk[-self.max_chunk_length//2:]
            selected_chunks.append(chunk)
        
        return "\n\n---\n\n".join(selected_chunks)
    
    def _analyze_content_types(self) -> Optional[Dict]:
        """
        Analyze chunks to determine appropriate question types.
        Uses AI analysis (more flexible) with pattern matching fallback.
        """
        return self._analyze_content_types_inline()
    
    def _analyze_content_types_inline(self) -> Optional[Dict]:
        """
        Inline content analysis using AI (more flexible than pattern matching).
        Falls back to pattern matching if AI fails.
        """
        if not self.all_chunks:
            return None
        
        # Try AI analysis first (more flexible)
        try:
            # Combine chunks (truncate if too long)
            combined_text = "\n\n---\n\n".join(self.all_chunks)
            max_length = 12000
            if len(combined_text) > max_length:
                combined_text = combined_text[:max_length//2] + "\n\n[...]\n\n" + combined_text[-max_length//2:]
            
            question_types_description = """
1. Définition / Connaissance factuelle - Questions courtes testant la mémorisation de concepts clés
2. Distinction / Comparaison - Questions comparant des concepts proches, testant la compréhension fine
3. Calcul financier - Questions nécessitant des calculs numériques (formules, pourcentages, valeurs)
4. Scénario client (KYC/convenance) - Questions avec contexte client, testant le jugement professionnel
5. Réglementation et conformité - Questions sur obligations, règles, KYC, divulgation
6. Mesures du risque et du rendement - Questions interprétant des indicateurs (bêta, Sharpe, volatilité)
7. Classification / Catégorisation - Questions associant produits à catégories, styles de gestion
8. Piège / Distracteurs cognitifs - Questions "trouver l'incorrect", testant la précision
"""
            
            prompt = f"""Analysez le contenu suivant et déterminez quels types de questions sont les plus appropriés.

CONTENU À ANALYSER:
{combined_text}

TYPES DE QUESTIONS DISPONIBLES:
{question_types_description}

INSTRUCTIONS:
- Analysez le contenu pour déterminer quels types de questions conviennent le mieux
- Considérez le style, la complexité, et la nature du contenu
- Attribuez un score de 0.0 à 1.0 pour chaque type (1.0 = très approprié, 0.0 = pas approprié)
- Recommandez au moins 2-3 types pour créer de la variété
- Le type 4 (scénario) est toujours approprié comme option de base

Retournez votre réponse en JSON:
{{
  "recommended_types": {{
    "1": {{"score": 0.0-1.0, "reason": "Pourquoi ce type convient"}},
    "2": {{"score": 0.0-1.0, "reason": "Pourquoi ce type convient"}},
    ...
  }},
  "summary": "Résumé de l'analyse du contenu"
}}"""
            
            system_msg = (
                "Vous êtes un expert en analyse de contenu pédagogique. "
                "Analysez le contenu et recommandez les types de questions les plus appropriés. "
                "Répondez uniquement en JSON valide."
            )
            
            # Use content_analysis_model (gpt-5-nano) for this step
            result, tokens = self._call_api(prompt, system_msg, temperature=0.3, max_retries=2, model=self.content_analysis_model)
            
            if result and "recommended_types" in result:
                recommended = result["recommended_types"]
                
                # Format output
                formatted = {}
                type_names = {
                    "1": "définition", "2": "distinction", "3": "calcul", "4": "scénario",
                    "5": "réglementation", "6": "mesure_risque", "7": "classification", "8": "piège"
                }
                
                for type_id, info in recommended.items():
                    if isinstance(info, dict) and "score" in info:
                        score = float(info.get("score", 0))
                        if score >= 0.3:  # Minimum threshold
                            formatted[type_id] = {
                                "name": type_names.get(type_id, "unknown"),
                                "score": score,
                                "reason": info.get("reason", "")
                            }
                
                # Always include scenario type (type 4) as it's versatile
                if "4" not in formatted:
                    formatted["4"] = {"name": "scénario", "score": 0.5, "reason": "Type polyvalent toujours approprié"}
                
                # Sort by score
                return dict(sorted(formatted.items(), key=lambda x: x[1]["score"], reverse=True)) if formatted else None
            else:
                # Fall through to pattern matching
                self._log("  AI analysis failed, using pattern matching fallback")
                return self._analyze_content_types_pattern_matching()
                
        except Exception as e:
            self._log(f"  AI analysis error: {e}, using pattern matching fallback")
            return self._analyze_content_types_pattern_matching()
    
    def _analyze_content_types_pattern_matching(self) -> Optional[Dict]:
        """
        Fallback pattern-matching analysis (used if AI fails).
        """
        type_patterns = {
            "1": {"keywords": ["définition", "est défini", "signifie", "désigne", "caractéristique", "principe fondamental"],
                  "indicators": ["concept", "terme", "notion", "définition", "caractéristique"]},
            "2": {"keywords": ["différence", "distinguer", "comparer", "contrairement", "vs", "versus"],
                  "indicators": ["comparaison", "différence", "distinction", "opposition"]},
            "3": {"keywords": ["calculer", "formule", "équation", "%", "montant", "valeur", "rendement", "ratio", "taux"],
                  "indicators": ["formule", "calcul", "pourcentage", "montant", "valeur", "rendement", "ratio", "taux d'intérêt"]},
            "4": {"keywords": ["client", "conseiller", "recommandation", "profil", "situation", "besoin", "objectif"],
                  "indicators": ["client", "conseiller", "recommandation", "profil", "situation", "besoin", "objectif", "horizon"]},
            "5": {"keywords": ["doit", "est tenu", "obligation", "réglementation", "conformité", "KYC", "convenance", "divulgation"],
                  "indicators": ["réglementation", "conformité", "obligation", "doit", "est tenu de", "KYC", "convenance", "divulgation"]},
            "6": {"keywords": ["risque", "rendement", "bêta", "alpha", "sharpe", "treynor", "écart-type", "volatilité", "variance"],
                  "indicators": ["risque", "rendement", "bêta", "alpha", "sharpe", "treynor", "écart-type", "volatilité", "variance", "ratio"]},
            "7": {"keywords": ["catégorie", "classification", "type", "classe", "groupe", "famille", "secteur"],
                  "indicators": ["catégorie", "classification", "type", "classe", "groupe", "famille", "secteur", "catégorisation"]},
            "8": {"keywords": ["incorrect", "faux", "exception", "ne s'applique pas", "n'est pas", "contraire"],
                  "indicators": ["exception", "incorrect", "faux", "ne s'applique pas", "contraire"]}
        }
        
        type_names = {
            "1": "définition", "2": "distinction", "3": "calcul", "4": "scénario",
            "5": "réglementation", "6": "mesure_risque", "7": "classification", "8": "piège"
        }
        
        all_text = "\n\n".join(self.all_chunks).lower()
        scores = {}
        
        for type_id, patterns in type_patterns.items():
            keyword_matches = sum(1 for kw in patterns["keywords"] if kw in all_text)
            indicator_matches = sum(1 for ind in patterns["indicators"] if ind in all_text)
            
            keyword_score = min(keyword_matches / max(len(patterns["keywords"]), 1), 1.0) * 0.6
            indicator_score = min(indicator_matches / max(len(patterns["indicators"]), 1), 1.0) * 0.4
            
            score = keyword_score + indicator_score
            if score >= 0.3:  # Minimum threshold
                scores[type_id] = {
                    "name": type_names[type_id],
                    "score": score
                }
        
        # Always include scenario type (type 4) as it's versatile
        if "4" not in scores:
            scores["4"] = {"name": "scénario", "score": 0.5}
        
        # Sort by score
        return dict(sorted(scores.items(), key=lambda x: x[1]["score"], reverse=True)) if scores else None
    
    def stage1_generate_core(
        self,
        text: str,
        count: int,
        previous_questions: str = ""
    ) -> List[Dict]:
        """
        Stage 1: Generate core questions with correct answers only.
        """
        self._log(f"\n{'='*60}")
        self._log("STAGE 1: Core Question Generation")
        self._log(f"{'='*60}")

        if not self.prompts.get("stage1"):
            raise ValueError("Stage 1 prompt not loaded")

        # Format question types guidance if available
        question_types_guidance = ""
        if self.question_types_guidance:
            guidance_lines = [
                "## Types de Questions Recommandés pour ce Contenu",
                "",
                "Basé sur l'analyse du contenu, les types de questions suivants sont particulièrement appropriés:",
                ""
            ]
            for type_id, type_info in self.question_types_guidance.items():
                guidance_lines.append(f"### Type {type_id}: {type_info['name']}")
                guidance_lines.append(f"- Score de pertinence: {type_info['score']:.2f}")
                guidance_lines.append("")
            guidance_lines.append(
                "**Instructions:** Variez les types de questions dans votre génération. "
                "Priorisez les types avec les scores les plus élevés, mais incluez une variété pour créer un ensemble équilibré. "
                "Ne vous limitez pas uniquement aux scénarios - utilisez aussi des questions de définition, calcul, distinction, etc. selon ce qui convient au contenu."
            )
            guidance_lines.append("")
            question_types_guidance = "\n".join(guidance_lines)

        prompt = self.prompts["stage1"].format(
            text=text,
            count=count,
            previous_questions=previous_questions,
            question_types_guidance=question_types_guidance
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
            self._log(f"  Failed to generate questions: {tokens}")
            return []

    def stage2_generate_distractors(self, question: Dict) -> Dict:
        """
        Stage 2: Generate 3 high-quality distractors for a question.
        """
        if not self.prompts.get("stage2"):
            raise ValueError("Stage 2 prompt not loaded")

        correct_text = question.get("correct_answer_text", "")
        correct_length = len(correct_text)

        # Calculate target length range (±20%)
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
                # Fix common issue where model uses wrong letter
                # The correct answer should always be A at this stage (before randomization)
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
        """
        Assemble a complete question from Stage 1 and Stage 2 outputs.
        Initially assigns correct answer to A, randomization happens in Stage 4.
        """
        distractor_texts = [d.get("text", "") for d in distractors.get("distractors", [])]

        # Ensure we have exactly 3 distractors
        while len(distractor_texts) < 3:
            distractor_texts.append("[DISTRACTOR GENERATION FAILED]")

        # Assemble options (correct answer at A initially)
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
            "correct_answer": "A",  # Will be randomized in Stage 4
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

    def process_question(self, core: Dict, question_index: int) -> Optional[Dict]:
        """
        Process a single question through Stages 2 and 3 (sequential).
        """
        self._log(f"\n  Processing question {question_index}...")

        # Stage 2: Generate distractors
        self._log(f"    Stage 2: Generating distractors...")
        distractors = self.stage2_generate_distractors(core)

        if not distractors.get("distractors"):
            self._log(f"    Stage 2 FAILED for question {question_index}")
            return None

        # Assemble question
        assembled = self.assemble_question(core, distractors, question_index)

        # Stage 3: Generate explanation
        self._log(f"    Stage 3: Generating explanation...")
        explanation_result = self.stage3_generate_explanation(assembled)

        if explanation_result.get("explanation"):
            assembled["explanation"] = explanation_result["explanation"]
            assembled["pipeline_metadata"]["stage3_complete"] = True
        else:
            assembled["explanation"] = core.get("justification", "")
            assembled["pipeline_metadata"]["stage3_complete"] = False
            self._log(f"    Stage 3 FAILED - using fallback explanation")

        return assembled
    
    def process_question_stage2(self, core: Dict, question_index: int) -> Tuple[int, Optional[Dict]]:
        """
        Process Stage 2 only (for parallelization).
        Returns: (question_index, distractors_dict or None)
        """
        distractors = self.stage2_generate_distractors(core)
        if not distractors.get("distractors"):
            return question_index, None
        return question_index, {"core": core, "distractors": distractors}
    
    def process_question_stage3(self, assembled: Dict, question_index: int) -> Tuple[int, Optional[str]]:
        """
        Process Stage 3 only (for parallelization).
        Returns: (question_index, explanation or None)
        """
        explanation_result = self.stage3_generate_explanation(assembled)
        explanation = explanation_result.get("explanation")
        if not explanation:
            explanation = assembled.get("concept_tested", "")  # Fallback
        return question_index, explanation

    def run_pipeline(
        self,
        text: str,
        count: int,
        batch_size: int = 3,
        parallel_stages: bool = True,
        max_workers: int = 3
    ) -> List[Dict]:
        """
        Run the complete multi-stage pipeline.
        
        Args:
            text: Full text or chunk directory path
            count: Number of questions to generate
            batch_size: Questions per Stage 1 batch
            parallel_stages: If True, parallelize Stages 2 and 3
            max_workers: Max parallel workers for Stages 2/3
        """
        self._log(f"\n{'='*60}")
        self._log("MULTI-STAGE MCQ GENERATION PIPELINE")
        self._log(f"{'='*60}")
        self._log(f"Target: {count} questions")
        self._log(f"Model: {self.model}")
        self._log(f"Batch size: {batch_size}")
        self._log(f"Parallel stages: {parallel_stages}")
        
        # Load chunks if text is a directory path
        if isinstance(text, str) and Path(text).is_dir():
            chunk_files = sorted(Path(text).glob("chunk_*.txt"))
            self.all_chunks = [f.read_text(encoding='utf-8') for f in chunk_files]
            self.chunk_usage = [0] * len(self.all_chunks)
            self._log(f"Loaded {len(self.all_chunks)} chunks from directory")
            
            # Analyze content to determine appropriate question types
            self._log("Analyzing content for appropriate question types...")
            self.question_types_guidance = self._analyze_content_types()
            if self.question_types_guidance:
                self._log(f"  Recommended question types: {', '.join([t['name'] for t in self.question_types_guidance.values()])}")
            else:
                self.question_types_guidance = None
                self._log("  Using default question types (scenario-focused)")
            
            # Use smart chunk selection for Stage 1
            text_for_stage1 = self._select_relevant_chunks(count)
        else:
            # Single text file - split into chunks for smart selection
            if isinstance(text, str):
                # Simple chunking: split by paragraphs or sections
                chunks = text.split("\n\n---\n\n")
                if len(chunks) == 1:
                    # No separators, create chunks of max_chunk_length
                    chunk_size = self.max_chunk_length
                    chunks = [text[i:i+chunk_size] for i in range(0, len(text), chunk_size)]
                self.all_chunks = chunks
                self.chunk_usage = [0] * len(self.all_chunks)
                
                # Analyze content to determine appropriate question types
                self._log("Analyzing content for appropriate question types...")
                self.question_types_guidance = self._analyze_content_types_inline()
                if self.question_types_guidance:
                    self._log(f"  Recommended question types: {', '.join([t['name'] for t in self.question_types_guidance.values()])}")
                else:
                    self.question_types_guidance = None
                    self._log("  Using default question types (scenario-focused)")
                
                text_for_stage1 = self._select_relevant_chunks(count)
            else:
                self.question_types_guidance = None
                text_for_stage1 = text

        all_questions = []
        self.stats["total_questions_in"] = count

        # Process in batches to avoid overwhelming the API
        batches_needed = (count + batch_size - 1) // batch_size
        questions_generated = 0

        for batch_num in range(batches_needed):
            questions_in_batch = min(batch_size, count - questions_generated)

            self._log(f"\n--- Batch {batch_num + 1}/{batches_needed} ({questions_in_batch} questions) ---")

            # Prepare previous questions summary for duplicate avoidance
            previous_summary = ""
            if all_questions:
                summaries = [f"- {q['question'][:80]}..." for q in all_questions[-5:]]
                previous_summary = "\n\nQuestions déjà générées (évitez les doublons):\n" + "\n".join(summaries)

            # Stage 1: Generate core questions (use selected chunks)
            cores = self.stage1_generate_core(text_for_stage1, questions_in_batch, previous_summary)

            if not cores:
                self._log(f"  Batch {batch_num + 1} Stage 1 failed, skipping...")
                continue

            # Process each core question through Stages 2 and 3
            if parallel_stages and len(cores) > 1:
                # Parallel processing: Stage 2 for all, then Stage 3 for all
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
                # Sequential processing (original method)
                for i, core in enumerate(cores):
                    question_index = questions_generated + i + 1
                    processed = self.process_question(core, question_index)

                    if processed:
                        all_questions.append(processed)

            questions_generated += len(cores)
            
            # Update chunk selection for next batch if needed
            if self.all_chunks and questions_generated < count:
                text_for_stage1 = self._select_relevant_chunks(count - questions_generated)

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
    parser = argparse.ArgumentParser(description="Multi-Stage MCQ Generation Pipeline")
    parser.add_argument("--input", required=True, help="Path to input text file or chunks directory")
    parser.add_argument("--count", type=int, required=True, help="Number of questions to generate")
    parser.add_argument("--output", default=".tmp/pipeline", help="Output directory")
    parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use for question generation")
    parser.add_argument("--content-analysis-model", default="gpt-5-nano", help="OpenAI model to use for content analysis (Step 0)")
    parser.add_argument("--batch-size", type=int, default=3, help="Questions per Stage 1 batch")
    parser.add_argument("--max-chunks", type=int, default=5, help="Max chunks to send per batch (token optimization)")
    parser.add_argument("--max-chunk-length", type=int, default=8000, help="Max characters per chunk")
    parser.add_argument("--parallel", action="store_true", default=True, help="Parallelize Stages 2 and 3")
    parser.add_argument("--max-workers", type=int, default=3, help="Max parallel workers for Stages 2/3")
    parser.add_argument("--quiet", action="store_true", help="Suppress verbose output")

    args = parser.parse_args()

    # Check for existing lock file (prevent concurrent runs)
    try:
        from core.execution.common.lock_file import LockFile
        output_dir = Path(args.output)
        lock = LockFile(
            lock_path=output_dir / '.multistage_pipeline.lock',
            script_name='multistage_pipeline.py',
            context={'input': str(args.input), 'count': args.count}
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

    # Load input text or pass directory path for smart chunk selection
    input_path = Path(args.input)
    if input_path.is_file():
        text = input_path.read_text(encoding='utf-8')
    elif input_path.is_dir():
        # Pass directory path - pipeline will load chunks and use smart selection
        text = str(input_path)
    else:
        print(f"Error: Input path not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    # Run pipeline
    pipeline = MultiStagePipeline(
        api_key=api_key,
        model=args.model,
        content_analysis_model=args.content_analysis_model,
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

    # Print summary
    pipeline.print_summary()

    if not questions:
        print("\nNo questions generated!", file=sys.stderr)
        sys.exit(1)

    print(f"\n[OK] Pipeline complete. Output in {args.output}/")
    print(f"Next step: Run stage4_normalize.py then validate_mcq_ai.py")


if __name__ == "__main__":
    main()
