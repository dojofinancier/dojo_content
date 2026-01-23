#!/usr/bin/env python3
"""
Generate comprehensive notes for a syllabus element using PrimaryStore chunks.

Retrieves chunks from both primary_store_chunks (ERCI) and chunks (CCVM/NEGP),
then uses AI to generate comprehensive, textbook-style notes following the template.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
import re
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

try:
    from supabase import create_client, Client
except ImportError:
    print("Error: supabase-py not installed. Install with: pip install supabase", file=sys.stderr)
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

import os

# Import utilities
try:
    from ..primary_store.utils import LockFile, check_model_before_api_call, get_lock_path, ensure_utf8_output
except ImportError:
    try:
        from core.execution.primary_store.utils import LockFile, check_model_before_api_call, get_lock_path, ensure_utf8_output
    except ImportError:
        utils_path = Path(__file__).parent.parent / "primary_store"
        sys.path.insert(0, str(utils_path))
        from utils import LockFile, check_model_before_api_call, get_lock_path, ensure_utf8_output

SCRIPT_NAME = "generate_note"


def retrieve_chunks_for_element(
    supabase: Client,
    openai_client: OpenAI,
    element: Dict,
    course: str = "erci",
    top_k: int = 100
) -> List[Dict]:
    """
    Retrieve all chunks relevant to an element.
    
    Queries both:
    - primary_store_chunks (ERCI sources) - filtered by element via chunk_elements junction table
    - chunks (CCVM/NEGP existing content) - semantic search
    
    Returns chunks sorted by tier (A first) and relevance.
    """
    element_id = element.get("element_id", "")
    description = element.get("description", "")
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])
    
    # Build query
    query_parts = [description]
    query_parts.extend(keywords_fr[:5])
    query_parts.extend(keywords_en[:5])
    query_text = " ".join(query_parts)
    
    all_chunks = []
    
    # Query primary_store_chunks via junction table
    try:
        linked_chunks = supabase.table("chunk_elements").select("chunk_id").eq("element_id", element_id).execute()
        chunk_ids = [c["chunk_id"] for c in (linked_chunks.data or [])]
        
        if chunk_ids:
            # Query chunks by IDs in batches
            batch_size = 100
            for i in range(0, len(chunk_ids), batch_size):
                batch_ids = chunk_ids[i:i + batch_size]
                chunks_result = supabase.table("primary_store_chunks").select("*").in_("chunk_id", batch_ids).execute()
                if chunks_result.data:
                    all_chunks.extend(chunks_result.data)
    except Exception as e:
        print(f"  WARNING: Failed to query primary_store_chunks: {e}", file=sys.stderr)
    
    # Query CCVM/NEGP chunks using semantic search
    try:
        response = openai_client.embeddings.create(
            model="text-embedding-3-small",
            input=query_text
        )
        query_embedding = response.data[0].embedding
        
        for existing_course in ["ccvm_2", "negp"]:
            try:
                result = supabase.rpc(
                    "match_chunks",
                    {
                        "query_embedding": query_embedding,
                        "match_course": existing_course,
                        "match_module": None,
                        "match_threshold": 0.7,
                        "match_count": top_k // 2
                    }
                ).execute()
                
                if result.data:
                    all_chunks.extend(result.data)
            except:
                continue
    except Exception as e:
        print(f"  WARNING: Failed to query CCVM/NEGP chunks: {e}", file=sys.stderr)
    
    # Sort by tier (A > B > C) and then by similarity if available
    def sort_key(chunk):
        tier_order = {"A": 0, "B": 1, "C": 2}
        tier = chunk.get("tier", "C")
        similarity = chunk.get("similarity_score", 0)
        return (tier_order.get(tier, 2), -similarity)
    
    all_chunks.sort(key=sort_key)
    
    return all_chunks[:top_k]


def extract_volatile_facts(text: str) -> List[Dict]:
    """
    Extract volatile facts from text using regex patterns.
    
    Returns list of facts with context.
    """
    volatile_facts = []
    
    # Patterns for volatile facts
    patterns = [
        (r'\$[\d,]+(?:\.\d+)?', 'dollar_amount'),
        (r'\d+(?:\.\d+)?%', 'percentage'),
        (r'\d{1,2}\s*(?:janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)\s*\d{4}', 'date'),
        (r'dans\s+les\s+\d+\s+jours', 'deadline'),
        (r'sous\s+\d+\s+jours', 'deadline'),
    ]
    
    for pattern, fact_type in patterns:
        matches = re.finditer(pattern, text, re.IGNORECASE)
        for match in matches:
            # Get context (50 chars before and after)
            start = max(0, match.start() - 50)
            end = min(len(text), match.end() + 50)
            context = text[start:end]
            
            volatile_facts.append({
                "fact": match.group(),
                "type": fact_type,
                "context": context.strip()
            })
    
    return volatile_facts


def generate_note_with_ai(
    openai_client: OpenAI,
    element: Dict,
    chunks: List[Dict],
    sources: List[Dict]
) -> str:
    """
    Generate comprehensive note using AI.
    
    Uses gpt-5-mini by default, with model validation.
    """
    element_id = element.get("element_id", "")
    title = element.get("title", "")
    description = element.get("description", "")
    cognitive_level = element.get("cognitive_level", "")
    sub_points = element.get("sub_points", [])
    keywords_fr = element.get("keywords_fr", [])
    
    # Prepare chunk texts (limit to avoid token limits)
    chunk_texts = []
    for chunk in chunks[:50]:  # Limit to top 50 chunks
        text = chunk.get("chunk_text") or chunk.get("text", "")
        if text:
            chunk_texts.append({
                "text": text[:2000],  # Limit each chunk to 2000 chars
                "source": chunk.get("canonical_url", ""),
                "tier": chunk.get("tier", "C")
            })
    
    # Prepare source list
    source_list = []
    for source in sources:
        source_list.append({
            "url": source.get("url", ""),
            "title": source.get("title", ""),
            "tier": source.get("tier", "C")
        })
    
    # Build prompt
    prompt = f"""Tu es un expert en réglementation des valeurs mobilières au Canada. Génère des notes complètes et de qualité manuel pour l'élément suivant du programme ERCI/CIRE.

ÉLÉMENT: {element_id} - {title}

DESCRIPTION: {description}

NIVEAU COGNITIF: {cognitive_level}

SOUS-POINTS À COUVRIR:
{chr(10).join(f"- {sp}" for sp in sub_points)}

MOTS-CLÉS: {', '.join(keywords_fr[:10])}

CONTENU DISPONIBLE (chunks de sources):
{chr(10).join(f"[Source: {c['source']}, Tier: {c['tier']}]{chr(10)}{c['text'][:500]}...{chr(10)}" for c in chunk_texts[:20])}

SOURCES UTILISÉES:
{chr(10).join(f"- Tier {s['tier']}: {s['title']} ({s['url']})" for s in source_list)}

INSTRUCTIONS:
1. Génère des notes complètes en français suivant le template ci-dessous
2. Couvre TOUS les sous-points listés
3. Utilise le contenu des chunks fournis comme base
4. Ajoute des exemples pratiques pour les éléments "Mettre en application"
5. Ajoute des scénarios pour les éléments "Analyser"
6. Utilise les indicateurs cognitifs: 🔵 Connaître, 🟢 Comprendre, 🟡 Appliquer, 🔴 Analyser
7. Inclus des exemples concrets canadiens
8. Cite les sources avec leur tier
9. Longueur cible: 2000-3500 mots

TEMPLATE À SUIVRE:

# Élément {element_id}: {title}

## Résumé de l'élément

[2-3 phrases décrivant ce que couvre cet élément et pourquoi c'est important]

## Objectifs d'apprentissage

Selon le programme de l'ERCI, le candidat doit :

> {description}

**Niveau cognitif principal :** {cognitive_level}

### Décomposition des objectifs

- 🔵 **Connaître:**
  - [Sous-points à mémoriser]

- 🟢 **Comprendre:**
  - [Concepts à expliquer]

- 🟡 **Appliquer:**
  - [Compétences à démontrer]

- 🔴 **Analyser:**
  - [Scénarios à évaluer]

## Contenu détaillé

[Pour chaque sous-point, génère une section complète avec:]
- Explication en prose (style manuel)
- Points clés
- Exemples pratiques (si applicable)
- Calculs détaillés (si applicable)

## Liens avec d'autres éléments

[Liens vers éléments connexes]

## Points d'attention pour l'examen

⚠️ **Pièges courants:**
- [Pièges fréquents]

✅ **Concepts fréquemment testés:**
- [Concepts importants]

## Résumé en points

[5-10 points de synthèse]

## Sources

| Tier | Source | Consulté |
|------|--------|----------|
[Tableau des sources avec dates]

Génère maintenant les notes complètes:"""

    # Check model before API call
    model = "gpt-5-mini"
    check_model_before_api_call(model, "generate_note")
    
    # GPT-5 models only support default temperature (1.0)
    api_params = {
        "model": model,
        "messages": [
            {"role": "system", "content": "Tu es un expert en réglementation des valeurs mobilières au Canada. Tu génères des notes pédagogiques complètes et précises en français."},
            {"role": "user", "content": prompt}
        ],
        "max_completion_tokens": 8000  # Allow for comprehensive notes
    }
    
    # Only add temperature for non-GPT-5 models
    if not model.startswith("gpt-5"):
        api_params["temperature"] = 0.7
    
    try:
        response = openai_client.chat.completions.create(**api_params)
        
        note_content = response.choices[0].message.content
        
        # Track token usage if available
        usage_data = None
        if hasattr(response, 'usage') and response.usage:
            usage_data = {
                "input_tokens": response.usage.prompt_tokens,
                "output_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens
            }
        
        # Extract volatile facts
        volatile_facts = extract_volatile_facts(note_content)
        
        return note_content, volatile_facts, usage_data
        
    except Exception as e:
        print(f"  ERROR: Failed to generate note: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return None, []


def main():
    ensure_utf8_output()
    parser = argparse.ArgumentParser(description="Generate comprehensive notes for a syllabus element")
    parser.add_argument("--syllabus", required=True, help="Path to syllabus_elements.json")
    parser.add_argument("--sources", required=True, help="Path to sources_validated.json or sources_selected.json")
    parser.add_argument("--output-dir", required=True, help="Output directory for notes")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--element", required=True, help="Element ID to generate note for (e.g., '1.1')")
    parser.add_argument("--top-k", type=int, default=100, help="Maximum chunks to retrieve")
    
    args = parser.parse_args()
    
    syllabus_path = Path(args.syllabus)
    sources_path = Path(args.sources)
    output_dir = Path(args.output_dir)
    
    if not syllabus_path.exists():
        print(f"Error: Syllabus file not found: {syllabus_path}", file=sys.stderr)
        sys.exit(1)
    
    if not sources_path.exists():
        print(f"Error: Sources file not found: {sources_path}", file=sys.stderr)
        sys.exit(1)
    
    # Get Supabase credentials
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    
    if not supabase_url or not supabase_key:
        print("Error: SUPABASE_URL and SUPABASE_KEY must be set in environment", file=sys.stderr)
        sys.exit(1)
    
    supabase = create_client(supabase_url, supabase_key)
    
    # Get OpenAI client
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        print("Error: OPENAI_API_KEY must be set in environment", file=sys.stderr)
        sys.exit(1)
    openai_client = OpenAI(api_key=openai_key)
    
    # Check for lock file
    lock_path = get_lock_path(SCRIPT_NAME, output_dir)
    lock = LockFile(lock_path, SCRIPT_NAME)
    
    if not lock.acquire():
        print(f"Error: Script already running. Lock file: {lock_path}", file=sys.stderr)
        sys.exit(1)
    
    try:
        # Load syllabus
        with open(syllabus_path, 'r', encoding='utf-8') as f:
            syllabus_data = json.load(f)
        
        # Find target element
        elements = syllabus_data.get("elements", [])
        target_element = next((e for e in elements if e.get("element_id") == args.element), None)
        
        # If not in JSON, try database
        if not target_element:
            try:
                db_element = supabase.table("syllabus_elements").select("*").eq("element_id", args.element).execute()
                if db_element.data:
                    target_element = db_element.data[0]
            except:
                pass
        
        if not target_element:
            print(f"Error: Element {args.element} not found", file=sys.stderr)
            sys.exit(1)
        
        # Load sources
        with open(sources_path, 'r', encoding='utf-8') as f:
            sources_data = json.load(f)
        
        sources_list = sources_data.get("sources_selected", sources_data.get("validated_sources", []))
        if "validated_sources" in sources_data:
            sources_list = [
                s for s in sources_list 
                if s.get("relevance_validation", {}).get("is_relevant", False) == True
            ]
        
        # Filter sources for this element
        element_sources = [s for s in sources_list if s.get("element_id") == args.element]
        
        print(f"Generating note for element {args.element}...")
        print(f"Title: {target_element.get('title', '')[:60]}...")
        print(f"Sources: {len(element_sources)}")
        print()
        
        # Retrieve chunks
        print("Retrieving chunks from PrimaryStore...")
        chunks = retrieve_chunks_for_element(
            supabase,
            openai_client,
            target_element,
            course=args.course,
            top_k=args.top_k
        )
        print(f"  Found {len(chunks)} chunks")
        
        if not chunks:
            print("  WARNING: No chunks found. Note may be incomplete.", file=sys.stderr)
        
        # Initialize element cost tracker
        try:
            try:
                from core.execution.primary_store.element_cost_tracker import get_tracker
            except ImportError:
                # Fallback: try relative import
                element_tracker_path = Path(__file__).parent.parent / "primary_store" / "element_cost_tracker.py"
                import importlib.util
                spec = importlib.util.spec_from_file_location("element_cost_tracker", element_tracker_path)
                element_tracker_module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(element_tracker_module)
                get_tracker = element_tracker_module.get_tracker
            cost_tracker = get_tracker(course=args.course, notes_dir=output_dir)
        except Exception as e:
            print(f"  WARNING: Could not import element cost tracker: {e}", file=sys.stderr)
            cost_tracker = None
        
        # Generate note
        print("Generating note with AI...")
        note_content, volatile_facts, usage_data = generate_note_with_ai(
            openai_client,
            target_element,
            chunks,
            element_sources
        )
        
        if not note_content:
            print("  ERROR: Failed to generate note", file=sys.stderr)
            sys.exit(1)
        
        print(f"  Generated note ({len(note_content)} chars)")
        print(f"  Found {len(volatile_facts)} volatile facts")
        
        # Track token usage
        if cost_tracker and usage_data:
            cost_tracker.add_chat_completion(
                element_id=args.element,
                model="gpt-5-mini",
                input_tokens=usage_data["input_tokens"],
                output_tokens=usage_data["output_tokens"],
                operation="note_generation"
            )
            print(f"  Token usage: {usage_data['input_tokens']:,} in + {usage_data['output_tokens']:,} out = {usage_data['total_tokens']:,} total")
        
        # Save note
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Create element subdirectory
        section_id = args.element.split('.')[0]
        element_dir = output_dir / f"element_{section_id}"
        element_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate filename
        title_slug = target_element.get("title", "").lower()[:50]
        title_slug = re.sub(r'[^a-z0-9]+', '_', title_slug)
        filename = f"{args.element}_{title_slug}.md"
        note_path = element_dir / filename
        
        with open(note_path, 'w', encoding='utf-8') as f:
            f.write(note_content)
        
        print(f"[OK] Saved note to: {note_path}")
        
        # Save volatile facts if any
        if volatile_facts:
            volatile_path = output_dir / "volatile_facts" / f"{args.element}_volatile_facts.json"
            volatile_path.parent.mkdir(parents=True, exist_ok=True)
            
            volatile_data = {
                "element_id": args.element,
                "extracted_at": datetime.now().isoformat(),
                "facts": volatile_facts
            }
            
            with open(volatile_path, 'w', encoding='utf-8') as f:
                json.dump(volatile_data, f, indent=2, ensure_ascii=False)
            
            print(f"[OK] Saved {len(volatile_facts)} volatile facts to: {volatile_path}")
        
        # Save cost tracker
        if cost_tracker:
            cost_tracker.save()
            totals = cost_tracker.get_totals()
            print(f"\n[OK] Cost tracking updated. Total: ${totals['total_cost']:.4f}")
        
        # Store in database
        try:
            note_record = {
                "element_id": args.element,
                "content_md": note_content,
                "metadata": {
                    "chunks_used": len(chunks),
                    "sources_used": len(element_sources),
                    "volatile_facts_count": len(volatile_facts),
                    "word_count": len(note_content.split()),
                    "generated_at": datetime.now().isoformat()
                },
                "version": 1,
                "status": "draft"
            }
            
            result = supabase.table("primary_store_notes").upsert(
                note_record,
                on_conflict="element_id"
            ).execute()
            
            print(f"[OK] Stored note in database")
            
            # Get note_id for section storage
            note_id = None
            if result.data:
                note_id = result.data[0].get("note_id")
            
            # Parse and store note sections (skip if already stored)
            try:
                try:
                    existing_sections = supabase.table("note_sections").select("section_id", count="exact").eq("element_id", args.element).execute()
                    if getattr(existing_sections, "count", 0) and existing_sections.count > 0:
                        print("  [OK] Sections already stored, skipping parse")
                        return
                except Exception:
                    pass

                print("Parsing note into sections...")
                try:
                    from .parse_and_store_note_sections import (
                        parse_note_into_sections,
                        generate_embeddings_for_sections,
                        store_sections_in_database
                    )
                except ImportError:
                    try:
                        from core.execution.notes.parse_and_store_note_sections import (
                            parse_note_into_sections,
                            generate_embeddings_for_sections,
                            store_sections_in_database
                        )
                    except ImportError:
                        module_path = Path(__file__).parent / "parse_and_store_note_sections.py"
                        import importlib.util
                        spec = importlib.util.spec_from_file_location("parse_and_store_note_sections", module_path)
                        module = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(module)
                        parse_note_into_sections = module.parse_note_into_sections
                        generate_embeddings_for_sections = module.generate_embeddings_for_sections
                        store_sections_in_database = module.store_sections_in_database
                
                sections = parse_note_into_sections(note_content)
                print(f"  Found {len(sections)} sections")
                
                if sections:
                    print("  Generating embeddings...")
                    embeddings, _usage_data = generate_embeddings_for_sections(openai_client, sections)
                    
                    if embeddings and len(embeddings) == len(sections):
                        print("  Storing sections in database...")
                        stored_count = store_sections_in_database(
                            supabase,
                            args.element,
                            note_id,
                            sections,
                            embeddings
                        )
                        print(f"  [OK] Stored {stored_count} sections")
                    else:
                        print("  WARNING: Failed to generate embeddings for sections", file=sys.stderr)
                
            except ImportError:
                print("  WARNING: Could not import section parsing functions. Run parse_and_store_note_sections.py separately.", file=sys.stderr)
            except Exception as e:
                print(f"  WARNING: Failed to store sections: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc()
                
        except Exception as e:
            print(f"  WARNING: Failed to store in database: {e}", file=sys.stderr)
        
        print(f"\n[OK] Note generation complete for element {args.element}")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
