#!/usr/bin/env python3
"""
Chunk and embed sources into Supabase.
Creates chunks with embeddings and stores in pgvector.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
import time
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

# Import utilities (handle both relative and absolute imports)
try:
    from .utils import LockFile, get_lock_path
except ImportError:
    # Fallback for direct script execution
    utils_path = Path(__file__).parent
    sys.path.insert(0, str(utils_path))
    from utils import LockFile, get_lock_path

SCRIPT_NAME = "embed_chunks"

# Import cost tracker (handle if not available)
try:
    from core.execution.primary_store.track_costs import CostTracker
except ImportError:
    CostTracker = None


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 150) -> List[Dict]:
    """
    Chunk text by headings (H2/H3) if available, else by length.
    
    Returns list of chunks with metadata.
    """
    chunks = []
    
    # Try to split by headings first
    lines = text.split('\n')
    current_chunk = []
    current_length = 0
    current_section = ""
    
    for line in lines:
        line_stripped = line.strip()
        
        # Detect headings (lines that are short, bold, or all caps)
        is_heading = (
            len(line_stripped) < 100 and
            (line_stripped.isupper() or
             line_stripped.startswith('#') or
             (len(line_stripped.split()) <= 10 and line_stripped.isalnum()))
        )
        
        if is_heading:
            # Save current chunk if it exists
            if current_chunk and current_length >= chunk_size * 0.5:  # At least half size
                chunk_text = '\n'.join(current_chunk)
                chunks.append({
                    "text": chunk_text,
                    "section_path": current_section,
                    "length": len(chunk_text)
                })
            
            # Start new chunk
            current_section = line_stripped
            current_chunk = [line]
            current_length = len(line)
        else:
            current_chunk.append(line)
            current_length += len(line) + 1  # +1 for newline
            
            # If chunk is large enough, save it
            if current_length >= chunk_size:
                chunk_text = '\n'.join(current_chunk)
                chunks.append({
                    "text": chunk_text,
                    "section_path": current_section,
                    "length": len(chunk_text)
                })
                
                # Start overlap
                overlap_lines = current_chunk[-overlap//50:] if len(current_chunk) > overlap//50 else []
                current_chunk = overlap_lines
                current_length = sum(len(l) + 1 for l in overlap_lines)
    
    # Save final chunk
    if current_chunk:
        chunk_text = '\n'.join(current_chunk)
        if len(chunk_text.strip()) > 100:  # Only save if substantial
            chunks.append({
                "text": chunk_text,
                "section_path": current_section,
                "length": len(chunk_text)
            })
    
    # If no chunks created (text too short), create one chunk
    if not chunks and text.strip():
        chunks.append({
            "text": text,
            "section_path": "",
            "length": len(text)
        })
    
    return chunks


def generate_embeddings(texts: List[str], openai_client: OpenAI, model: str = "text-embedding-3-small") -> List[List[float]]:
    """Generate embeddings for a list of texts."""
    embeddings = []
    
    # Batch embeddings (OpenAI supports up to 2048 texts per request)
    batch_size = 100
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        try:
            response = openai_client.embeddings.create(
                model=model,
                input=batch
            )
            batch_embeddings = [item.embedding for item in response.data]
            embeddings.extend(batch_embeddings)
            print(f"    Generated embeddings for batch {i//batch_size + 1} ({len(batch)} texts)")
            time.sleep(0.1)  # Rate limiting
        except Exception as e:
            print(f"    ERROR: Embedding generation failed: {e}", file=sys.stderr)
            # Create zero vectors as fallback
            embeddings.extend([[0.0] * 1536] * len(batch))
    
    return embeddings


def embed_document(document: Dict, supabase: Client, openai_client: OpenAI, 
                  source: Dict, element_id: Optional[str], chunk_size: int, overlap: int,
                  cost_tracker: Optional[CostTracker] = None, course: str = "erci") -> List[Dict]:
    """
    Chunk and embed a document, store in Supabase.
    
    Returns list of chunk records inserted.
    """
    source_id = source.get("source_id") or document.get("source_id")
    document_id = f"doc_{document.get('content_hash', 'unknown')[:16]}"
    
    # Get extracted text
    extracted_text = document.get("extracted_text", "")
    if not extracted_text and document.get("extracted_text_path"):
        text_path = Path(document.get("extracted_text_path"))
        if text_path.exists():
            extracted_text = text_path.read_text(encoding='utf-8')
    
    if not extracted_text:
        print(f"    WARNING: No text to chunk for document {document_id}")
        return []
    
    print(f"    Chunking {len(extracted_text)} chars...")
    
    # Chunk text
    chunks = chunk_text(extracted_text, chunk_size, overlap)
    print(f"    Created {len(chunks)} chunks")
    
    if not chunks:
        return []
    
    # Generate embeddings
    chunk_texts = [chunk["text"] for chunk in chunks]
    print(f"    Generating embeddings...")
    embeddings = generate_embeddings(chunk_texts, openai_client)
    
    # Track cost
    if cost_tracker:
        # Estimate tokens (rough: 1 token ≈ 4 chars)
        total_tokens = sum(len(text) // 4 for text in chunk_texts)
        cost_tracker.add_embedding(total_tokens)
    
    # Prepare chunk records for Supabase primary_store_chunks table
    # Chunks are element-agnostic; element linkage is done via chunk_elements junction table
    
    chunk_records = []
    chunk_element_links = []  # Will be inserted into chunk_elements junction table
    
    for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
        # Extract all useful metadata from source and document
        component_scores = source.get("component_scores", {})
        relevance_validation = source.get("relevance_validation", {})
        
        chunk_record = {
            # Core chunk data
            "chunk_text": chunk["text"],
            "chunk_index": i,  # 0-based index within document
            "embedding": embedding,
            "token_count": len(chunk["text"]) // 4,  # Rough estimate
            "section_path": chunk.get("section_path", ""),
            
            # Document linkage
            "document_id": document_id,
            "content_hash": document.get("content_hash", ""),
            "source_type": document.get("source_type", "unknown"),
            "http_status": document.get("http_status"),
            "retrieved_at": document.get("retrieved_at", datetime.now().isoformat()),
            "version": document.get("version", 1),
            
            # Source metadata
            "source_id": source_id,
            "canonical_url": source.get("url", document.get("canonical_url", "")),
            "final_url": document.get("final_url", source.get("url", "")),
            "title": source.get("title", ""),
            "tier": source.get("tier", "C"),
            "reliability_score": source.get("reliability_score"),
            "language": source.get("language", "fr"),
            "status": source.get("status", "approved"),
            
            # Course (no element_id - chunks are element-agnostic)
            "course": course,
            
            # Additional metadata (flexible JSONB for extra fields)
            "metadata": {
                "query_id": source.get("query_id"),
                "provider": source.get("provider", "unknown"),
                "found_at": source.get("found_at"),
                "selected_at": source.get("selected_at"),
                "rank": source.get("rank"),
                "priority": source.get("priority"),
                "element_ids": source.get("element_ids", []),  # If source covers multiple elements
                "component_scores": component_scores,  # authority, traceability, recency, stability, consistency
                "relevance_validation": relevance_validation,  # relevance_score, reasoning, covered_sub_points, etc.
            }
        }
        chunk_records.append(chunk_record)
        
        # Prepare element linkage (will be inserted after chunks are created)
        if element_id:
            chunk_element_links.append({
                "element_id": element_id,
                "relevance_score": relevance_validation.get("relevance_score") if relevance_validation else None,
                "discovered_via": "initial_ingestion"
            })
    
    # Insert into Supabase
    print(f"    Inserting {len(chunk_records)} chunks into Supabase...")
    
    inserted_chunk_ids = []
    
    try:
        # Insert in batches (Supabase may have limits)
        batch_size = 50
        for i in range(0, len(chunk_records), batch_size):
            batch = chunk_records[i:i + batch_size]
            batch_start_idx = i
            
            # Prepare for Supabase
            # Note: Supabase pgvector expects embedding as array, not string
            supabase_batch = batch  # Use records directly (embedding is already a list)
            
            # Insert batch (use upsert to handle duplicates gracefully)
            # Unique constraint: (source_id, content_hash, chunk_index)
            try:
                result = supabase.table("primary_store_chunks").upsert(
                    supabase_batch,
                    on_conflict="source_id,content_hash,chunk_index"
                ).execute()
                
                # Extract chunk_ids from inserted records
                inserted_data = result.data if hasattr(result, 'data') and result.data else []
                for chunk_data in inserted_data:
                    chunk_id = chunk_data.get("chunk_id")
                    if chunk_id:
                        inserted_chunk_ids.append(chunk_id)
                
                print(f"      Inserted/updated batch {i//batch_size + 1} ({len(batch)} chunks)")
            except Exception as upsert_error:
                # Fallback: try insert and ignore duplicates
                try:
                    result = supabase.table("primary_store_chunks").insert(supabase_batch).execute()
                    inserted_data = result.data if hasattr(result, 'data') and result.data else []
                    for chunk_data in inserted_data:
                        chunk_id = chunk_data.get("chunk_id")
                        if chunk_id:
                            inserted_chunk_ids.append(chunk_id)
                    print(f"      Inserted batch {i//batch_size + 1} ({len(batch)} chunks)")
                except Exception as insert_error:
                    # If still fails, try to get existing chunk_ids by querying
                    print(f"      WARNING: Insert failed, querying existing chunks...", file=sys.stderr)
                    for chunk_record in batch:
                        try:
                            existing = supabase.table("primary_store_chunks").select("chunk_id").eq(
                                "source_id", chunk_record["source_id"]
                            ).eq("content_hash", chunk_record["content_hash"]).eq(
                                "chunk_index", chunk_record["chunk_index"]
                            ).execute()
                            if existing.data:
                                inserted_chunk_ids.append(existing.data[0]["chunk_id"])
                        except:
                            pass
        
        # Link chunks to elements via junction table
        if element_id and chunk_element_links:
            print(f"    Linking chunks to element {element_id}...")
            
            # If we don't have chunk_ids from insert, query them
            if len(inserted_chunk_ids) != len(chunk_records):
                # Query chunk_ids for the records we just inserted
                for chunk_record in chunk_records:
                    try:
                        existing = supabase.table("primary_store_chunks").select("chunk_id").eq(
                            "source_id", chunk_record["source_id"]
                        ).eq("content_hash", chunk_record["content_hash"]).eq(
                            "chunk_index", chunk_record["chunk_index"]
                        ).execute()
                        if existing.data and existing.data[0]["chunk_id"] not in inserted_chunk_ids:
                            inserted_chunk_ids.append(existing.data[0]["chunk_id"])
                    except:
                        pass
            
            # Match chunk_ids with element links (they should align)
            element_link_records = []
            for idx, link_data in enumerate(chunk_element_links):
                if idx < len(inserted_chunk_ids):
                    element_link_records.append({
                        "chunk_id": inserted_chunk_ids[idx],
                        "element_id": link_data["element_id"],
                        "relevance_score": link_data.get("relevance_score"),
                        "discovered_via": link_data.get("discovered_via", "initial_ingestion")
                    })
            
            # Insert element links (use upsert to handle duplicates)
            if element_link_records:
                try:
                    supabase.table("chunk_elements").upsert(
                        element_link_records,
                        on_conflict="chunk_id,element_id"
                    ).execute()
                    print(f"      Linked {len(element_link_records)} chunks to element {element_id}")
                except Exception as link_error:
                    print(f"      WARNING: Failed to link chunks to elements: {link_error}", file=sys.stderr)
    
    except Exception as e:
        print(f"    ERROR: Failed to insert chunks: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return []
    
    return chunk_records


def main():
    parser = argparse.ArgumentParser(description="Chunk and embed sources into Supabase")
    parser.add_argument("--ingestion-summary", required=True, help="Path to ingestion_summary.json")
    parser.add_argument("--sources", required=True, help="Path to sources_selected.json")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--element", help="Process only specific element (e.g., '1.1')")
    parser.add_argument("--chunk-size", type=int, default=1000, help="Chunk size in characters")
    parser.add_argument("--chunk-overlap", type=int, default=150, help="Chunk overlap in characters")
    parser.add_argument("--cost-log", help="Path to cost log file for tracking")
    
    args = parser.parse_args()
    
    ingestion_path = Path(args.ingestion_summary)
    sources_path = Path(args.sources)
    
    if not ingestion_path.exists():
        print(f"Error: Ingestion summary not found: {ingestion_path}", file=sys.stderr)
        sys.exit(1)
    
    if not sources_path.exists():
        print(f"Error: Sources file not found: {sources_path}", file=sys.stderr)
        sys.exit(1)
    
    # Load data
    with open(ingestion_path, 'r', encoding='utf-8') as f:
        ingestion_data = json.load(f)
    
    with open(sources_path, 'r', encoding='utf-8') as f:
        sources_data = json.load(f)
    
    documents = ingestion_data.get("documents", [])
    # Handle both formats: sources_selected or validated_sources
    sources_list = sources_data.get("sources_selected", sources_data.get("validated_sources", []))
    sources = {s.get("url"): s for s in sources_list}
    
    # Filter to specific element if requested
    if args.element:
        # Filter documents by matching sources
        filtered_docs = []
        for doc in documents:
            url = doc.get("canonical_url", "")
            source = sources.get(url)
            if source and source.get("element_id") == args.element:
                filtered_docs.append(doc)
        documents = filtered_docs
    
    # Get Supabase credentials
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    
    if not supabase_url or not supabase_key:
        print("Error: SUPABASE_URL and SUPABASE_KEY must be set in environment", file=sys.stderr)
        sys.exit(1)
    
    # Check for lock file to prevent concurrent execution
    lock_path = get_lock_path(SCRIPT_NAME, ingestion_path.parent)
    lock = LockFile(lock_path, SCRIPT_NAME)
    
    if not lock.acquire():
        print(f"Error: Script already running. Lock file: {lock_path}", file=sys.stderr)
        sys.exit(1)
    
    try:
        # Initialize clients
        supabase = create_client(supabase_url, supabase_key)
        openai_key = os.getenv("OPENAI_API_KEY")
        if not openai_key:
            print("Error: OPENAI_API_KEY must be set in environment", file=sys.stderr)
            sys.exit(1)
        openai_client = OpenAI(api_key=openai_key)
        
        # Load cost tracker
        cost_tracker = None
        if args.cost_log and CostTracker:
            cost_log_path = Path(args.cost_log)
            cost_tracker = CostTracker.load(cost_log_path)
        
        print(f"Embedding {len(documents)} documents...")
        print(f"Chunk size: {args.chunk_size}, Overlap: {args.chunk_overlap}\n")
        
        all_chunks = []
        
        for i, document in enumerate(documents, 1):
            url = document.get("canonical_url", "")
            source = sources.get(url, {})
            element_id = source.get("element_id")
            
            print(f"[{i}/{len(documents)}] Document: {url[:60]}...")
            
            try:
                chunks = embed_document(
                    document, supabase, openai_client, source, element_id,
                    args.chunk_size, args.chunk_overlap, cost_tracker, args.course
                )
                all_chunks.extend(chunks)
                print(f"  [OK] Embedded {len(chunks)} chunks")
            except Exception as e:
                print(f"  ERROR: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc()
                continue
        
        # Save cost tracker
        if cost_tracker and args.cost_log:
            cost_tracker.save(Path(args.cost_log))
        
        print(f"\n[OK] Embedded {len(all_chunks)} total chunks")
        
        if cost_tracker:
            print(f"[OK] Cost: {cost_tracker.embedding_tokens:,} tokens = ${cost_tracker.embedding_cost:.4f}")
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
