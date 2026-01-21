#!/usr/bin/env python3
"""
Analyze text chunks to determine appropriate question types.
Part of Layer 3: Execution (deterministic scripts).

This script analyzes content to recommend which of the 8 question types
are most appropriate for the given text.
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Set

# Question type definitions (matching output/question_types.md)
QUESTION_TYPES = {
    "1": {
        "name": "définition",
        "description": "Questions de définition / connaissance factuelle",
        "keywords": ["définition", "est défini", "signifie", "désigne", "caractéristique", "principe fondamental"],
        "content_indicators": ["concept", "terme", "notion", "définition", "caractéristique"]
    },
    "2": {
        "name": "distinction",
        "description": "Questions de distinction / comparaison",
        "keywords": ["différence", "distinguer", "comparer", "contrairement", "contrairement à", "vs", "versus"],
        "content_indicators": ["comparaison", "différence", "distinction", "opposition", "contrairement"]
    },
    "3": {
        "name": "calcul",
        "description": "Questions de calcul financier",
        "keywords": ["calculer", "formule", "équation", "%", "montant", "valeur", "rendement", "ratio", "taux"],
        "content_indicators": ["formule", "calcul", "pourcentage", "montant", "valeur", "rendement", "ratio", "taux d'intérêt"]
    },
    "4": {
        "name": "scénario",
        "description": "Questions de scénario client (KYC / convenance)",
        "keywords": ["client", "conseiller", "recommandation", "profil", "situation", "besoin", "objectif"],
        "content_indicators": ["client", "conseiller", "recommandation", "profil", "situation", "besoin", "objectif", "horizon"]
    },
    "5": {
        "name": "réglementation",
        "description": "Questions de réglementation et de conformité",
        "keywords": ["doit", "est tenu", "obligation", "réglementation", "conformité", "KYC", "convenance", "divulgation"],
        "content_indicators": ["réglementation", "conformité", "obligation", "doit", "est tenu de", "KYC", "convenance", "divulgation"]
    },
    "6": {
        "name": "mesure_risque",
        "description": "Questions sur les mesures du risque et du rendement",
        "keywords": ["risque", "rendement", "bêta", "alpha", "sharpe", "treynor", "écart-type", "volatilité", "variance"],
        "content_indicators": ["risque", "rendement", "bêta", "alpha", "sharpe", "treynor", "écart-type", "volatilité", "variance", "ratio"]
    },
    "7": {
        "name": "classification",
        "description": "Questions de classification / catégorisation",
        "keywords": ["catégorie", "classification", "type", "classe", "groupe", "famille", "secteur"],
        "content_indicators": ["catégorie", "classification", "type", "classe", "groupe", "famille", "secteur", "catégorisation"]
    },
    "8": {
        "name": "piège",
        "description": "Questions pièges / distracteurs cognitifs",
        "keywords": ["incorrect", "faux", "exception", "ne s'applique pas", "n'est pas", "contraire"],
        "content_indicators": ["exception", "incorrect", "faux", "ne s'applique pas", "contraire"]
    }
}


def analyze_chunks_with_ai(chunks: List[str], api_key: str, model: str = "gpt-5-nano") -> Dict[str, Dict]:
    """
    Use AI to analyze chunks and determine appropriate question types.
    More flexible and context-aware than pattern matching.
    
    Args:
        chunks: List of text chunks to analyze
        api_key: OpenAI API key
        model: Model to use for analysis
        
    Returns:
        Dictionary of recommended question types with scores
    """
    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
    except ImportError:
        print("Error: openai not installed. Install with: pip install openai", file=sys.stderr)
        return {}
    
    # Combine chunks (truncate if too long)
    combined_text = "\n\n---\n\n".join(chunks)
    max_length = 12000  # Keep it short for efficiency
    if len(combined_text) > max_length:
        # Take first and last parts
        combined_text = combined_text[:max_length//2] + "\n\n[...]\n\n" + combined_text[-max_length//2:]
    
    # Create analysis prompt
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
    
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "Vous êtes un expert en analyse de contenu pédagogique. Analysez le contenu et recommandez les types de questions les plus appropriés."},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"},
            temperature=0.3  # Lower temperature for more consistent analysis
        )
        
        result = json.loads(response.choices[0].message.content)
        recommended = result.get("recommended_types", {})
        
        # Format output to match expected structure
        formatted = {}
        for type_id, info in recommended.items():
            if isinstance(info, dict) and "score" in info:
                score = float(info["score"])
                if score >= 0.3:  # Minimum threshold
                    formatted[type_id] = {
                        "name": QUESTION_TYPES.get(type_id, {}).get("name", "unknown"),
                        "description": QUESTION_TYPES.get(type_id, {}).get("description", ""),
                        "score": score,
                        "reason": info.get("reason", "")
                    }
        
        # Always include scenario type (type 4) as it's versatile
        if "4" not in formatted:
            formatted["4"] = {
                "name": QUESTION_TYPES["4"]["name"],
                "description": QUESTION_TYPES["4"]["description"],
                "score": 0.5,
                "reason": "Type polyvalent toujours approprié"
            }
        
        # Sort by score (highest first)
        return dict(sorted(formatted.items(), key=lambda x: x[1]["score"], reverse=True))
        
    except Exception as e:
        print(f"Error in AI analysis: {e}", file=sys.stderr)
        # Fallback to pattern matching
        return analyze_chunks_pattern_matching(chunks)


def analyze_chunks_pattern_matching(chunks: List[str], min_score: float = 0.3) -> Dict[str, Dict]:
    """
    Fallback pattern-matching analysis (used if AI fails or not available).
    """
    all_scores = {type_id: [] for type_id in QUESTION_TYPES.keys()}
    
    # Analyze each chunk
    for chunk in chunks:
        chunk_lower = chunk.lower()
        for type_id, type_info in QUESTION_TYPES.items():
            score = 0.0
            
            # Check for keywords
            keyword_matches = sum(1 for keyword in type_info["keywords"] if keyword.lower() in chunk_lower)
            keyword_score = min(keyword_matches / len(type_info["keywords"]), 1.0) * 0.6
            
            # Check for content indicators
            indicator_matches = sum(1 for indicator in type_info["content_indicators"] if indicator.lower() in chunk_lower)
            indicator_score = min(indicator_matches / max(len(type_info["content_indicators"]), 1), 1.0) * 0.4
            
            score = keyword_score + indicator_score
            all_scores[type_id].append(score)
    
    # Calculate average scores across all chunks
    avg_scores = {}
    for type_id, score_list in all_scores.items():
        if score_list:
            avg_scores[type_id] = sum(score_list) / len(score_list)
        else:
            avg_scores[type_id] = 0.0
    
    # Get recommended types (above threshold)
    recommended = {}
    for type_id, avg_score in avg_scores.items():
        if avg_score >= min_score:
            recommended[type_id] = {
                "name": QUESTION_TYPES[type_id]["name"],
                "description": QUESTION_TYPES[type_id]["description"],
                "score": avg_score
            }
    
    # Always include scenario type (type 4) as it's versatile
    if "4" not in recommended:
        recommended["4"] = {
            "name": QUESTION_TYPES["4"]["name"],
            "description": QUESTION_TYPES["4"]["description"],
            "score": 0.5
        }
    
    # Sort by score (highest first)
    return dict(sorted(recommended.items(), key=lambda x: x[1]["score"], reverse=True))


def analyze_chunks_for_question_types(chunks: List[str], min_score: float = 0.3, use_ai: bool = True, api_key: str = None, model: str = "gpt-5-nano") -> Dict[str, Dict]:
    """
    Analyze multiple chunks and determine which question types are appropriate.
    
    Args:
        chunks: List of text chunks to analyze
        min_score: Minimum score threshold for a type to be recommended
        use_ai: If True, use AI analysis (more flexible). If False, use pattern matching.
        api_key: OpenAI API key (required if use_ai=True)
        model: Model to use for AI analysis
        
    Returns:
        Dictionary mapping question type IDs to recommended types with scores
    """
    if use_ai and api_key:
        return analyze_chunks_with_ai(chunks, api_key, model)
    else:
        return analyze_chunks_pattern_matching(chunks, min_score)


def format_question_types_guidance(recommended_types: Dict[str, Dict]) -> str:
    """
    Format recommended question types into guidance text for the prompt.
    """
    if not recommended_types:
        return ""
    
    guidance_lines = [
        "## Types de Questions Recommandés pour ce Contenu",
        "",
        "Basé sur l'analyse du contenu, les types de questions suivants sont particulièrement appropriés:",
        ""
    ]
    
    for type_id, type_info in recommended_types.items():
        guidance_lines.append(f"### Type {type_id}: {type_info['description']}")
        guidance_lines.append(f"- Score de pertinence: {type_info['score']:.2f}")
        guidance_lines.append("")
    
    guidance_lines.append(
        "**Instructions:** Variez les types de questions dans votre génération. "
        "Priorisez les types avec les scores les plus élevés, mais incluez une variété pour créer un ensemble équilibré."
    )
    guidance_lines.append("")
    
    return "\n".join(guidance_lines)


def main():
    parser = argparse.ArgumentParser(
        description="Analyze text chunks to determine appropriate question types"
    )
    parser.add_argument("--input", required=True, help="Path to input text file or chunks directory")
    parser.add_argument("--output", default=".tmp/content_analysis", help="Output directory")
    parser.add_argument("--min-score", type=float, default=0.3, help="Minimum score threshold (0-1)")
    parser.add_argument("--use-ai", action="store_true", default=True, help="Use AI analysis (default: True, more flexible)")
    parser.add_argument("--no-ai", action="store_true", help="Use pattern matching instead of AI (fallback)")
    parser.add_argument("--model", default="gpt-5-nano", help="Model to use for AI analysis (default: gpt-5-nano for cost efficiency)")
    
    args = parser.parse_args()
    
    input_path = Path(args.input)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Load chunks
    chunks = []
    if input_path.is_file():
        chunks = [input_path.read_text(encoding='utf-8')]
    elif input_path.is_dir():
        chunk_files = sorted(input_path.glob("chunk_*.txt"))
        chunks = [f.read_text(encoding='utf-8') for f in chunk_files]
    else:
        print(f"Error: Input path not found: {input_path}", file=sys.stderr)
        sys.exit(1)
    
    if not chunks:
        print("Error: No chunks found to analyze", file=sys.stderr)
        sys.exit(1)
    
    # Get API key if using AI
    api_key = None
    use_ai = args.use_ai and not args.no_ai
    if use_ai:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            print("Warning: OPENAI_API_KEY not set, falling back to pattern matching", file=sys.stderr)
            use_ai = False
    
    # Analyze chunks
    recommended_types = analyze_chunks_for_question_types(
        chunks, 
        args.min_score, 
        use_ai=use_ai, 
        api_key=api_key,
        model=args.model
    )
    
    # Format guidance
    guidance_text = format_question_types_guidance(recommended_types)
    
    # Save results
    output_file = output_dir / "question_types_analysis.json"
    output_file.write_text(json.dumps({
        "recommended_types": recommended_types,
        "guidance_text": guidance_text,
        "chunks_analyzed": len(chunks),
        "min_score_threshold": args.min_score
    }, indent=2, ensure_ascii=False), encoding='utf-8')
    
    # Also save guidance text separately for easy inclusion in prompts
    guidance_file = output_dir / "question_types_guidance.txt"
    guidance_file.write_text(guidance_text, encoding='utf-8')
    
    print(f"Analyzed {len(chunks)} chunks")
    print(f"Recommended question types: {len(recommended_types)}")
    print(f"\nRecommended types (by score):")
    for type_id, type_info in recommended_types.items():
        print(f"  Type {type_id} ({type_info['name']}): {type_info['score']:.2f}")
    print(f"\nResults saved to: {output_file}")
    print(f"Guidance text saved to: {guidance_file}")


if __name__ == "__main__":
    main()

