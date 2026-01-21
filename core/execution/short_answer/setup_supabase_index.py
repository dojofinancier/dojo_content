#!/usr/bin/env python3
"""
Setup Supabase vector index for CCVM_2 course modules.
Extracts PDFs, chunks text, generates embeddings, and stores in Supabase with pgvector.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import List, Dict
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


def extract_module_number(pdf_path: Path, course: str = None) -> int:
    """Extract module/chapter number from PDF filename."""
    filename = pdf_path.stem
    
    # NEGP format: "NEGP volume 1-Ch 1.pdf" -> 1, "NEGP volume 2-Ch 17.pdf" -> 17
    if course == "negp" or "NEGP" in filename.upper():
        # Extract number after "Ch "
        import re
        match = re.search(r'Ch\s+(\d+)', filename, re.IGNORECASE)
        if match:
            return int(match.group(1))
    
    # CCVM format: "CCVM VOL 2 2024-13.pdf" -> 13
    parts = filename.split('-')
    if len(parts) >= 2:
        try:
            return int(parts[-1])
        except ValueError:
            pass
    
    raise ValueError(f"Could not extract module number from filename: {pdf_path.name}")


def setup_supabase_table(supabase: Client) -> None:
    """Create table and indexes in Supabase if they don't exist."""
    # Note: This requires running SQL directly via Supabase dashboard or using SQL execution
    # For now, we'll assume the table is created manually or via migration
    # The SQL would be:
    """
    CREATE EXTENSION IF NOT EXISTS vector;
    
    CREATE TABLE IF NOT EXISTS chunks (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        module_num INTEGER NOT NULL,
        chunk_index INTEGER NOT NULL,
        chunk_text TEXT NOT NULL,
        embedding vector(3072),
        metadata JSONB DEFAULT '{}',
        created_at TIMESTAMP DEFAULT NOW(),
        UNIQUE(module_num, chunk_index)
    );
    
    CREATE INDEX IF NOT EXISTS chunks_embedding_idx ON chunks 
    USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
    
    CREATE INDEX IF NOT EXISTS chunks_module_idx ON chunks (module_num);
    """
    print("Note: Ensure Supabase table is created with pgvector extension.")
    print("See SQL schema in script comments or run via Supabase dashboard.")


def generate_embeddings(texts: List[str], api_key: str, model: str = "text-embedding-3-large") -> List[List[float]]:
    """Generate embeddings for a list of texts."""
    client = OpenAI(api_key=api_key)
    embeddings = []
    
    # Batch embeddings (OpenAI supports up to 2048 texts per request)
    batch_size = 100
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        response = client.embeddings.create(
            model=model,
            input=batch
        )
        batch_embeddings = [item.embedding for item in response.data]
        embeddings.extend(batch_embeddings)
        print(f"  Generated embeddings for batch {i//batch_size + 1} ({len(batch)} texts)")
        time.sleep(0.1)  # Rate limiting
    
    return embeddings


def index_module(
    pdf_path: Path,
    supabase: Client,
    openai_client: OpenAI,
    course_dir: Path,
    course: str,
    chunk_size: int = 6000,
    overlap: int = 200
) -> Dict:
    """
    Index a single module PDF to Supabase.
    
    Returns:
        Dictionary with indexing results
    """
    module_num = extract_module_number(pdf_path, course)
    print(f"\nProcessing Module {module_num}: {pdf_path.name}")
    
    # Step 1: Extract PDF text
    print("  Step 1: Extracting PDF text...")
    extracted_dir = course_dir / "tmp" / "short_answer_generation" / f"module_{module_num}_extracted"
    extracted_dir.mkdir(parents=True, exist_ok=True)
    
    # Use existing extract_pdf_text script
    import subprocess
    result = subprocess.run(
        ["python", str(core_dir / "execution" / "common" / "extract_pdf_text.py"),
         "--input", str(pdf_path),
         "--output", str(extracted_dir)],
        capture_output=True,
        text=True
    )
    
    if result.returncode != 0:
        raise RuntimeError(f"PDF extraction failed: {result.stderr}")
    
    pdf_name = pdf_path.stem
    extracted_text_file = extracted_dir / f"{pdf_name}.txt"
    if not extracted_text_file.exists():
        raise FileNotFoundError(f"Extracted text file not found: {extracted_text_file}")
    
    # Step 2: Chunk text
    print("  Step 2: Chunking text...")
    chunks_dir = course_dir / "tmp" / "short_answer_generation" / f"module_{module_num}_chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    
    # Import chunk_text - core_dir is already in sys.path
    from execution.common.chunk_text import chunk_text
    chunk_metadata = chunk_text(
        str(extracted_text_file),
        str(chunks_dir),
        chunk_size=chunk_size,
        overlap=overlap,
        use_cache=True
    )
    
    # Step 3: Load chunks
    chunks = []
    for chunk_info in chunk_metadata.get("chunks", []):
        chunk_file = Path(chunk_info["file"])
        if chunk_file.exists():
            chunk_text_content = chunk_file.read_text(encoding='utf-8')
            chunks.append({
                "index": chunk_info["chunk_id"],
                "text": chunk_text_content,
                "start_char": chunk_info["start_char"],
                "end_char": chunk_info["end_char"]
            })
    
    print(f"  Loaded {len(chunks)} chunks")
    
    # Step 4: Check if already indexed
    print("  Step 3: Checking existing chunks in Supabase...")
    existing = supabase.table("chunks").select("chunk_index").eq("course", course).eq("module_num", module_num).execute()
    existing_indices = {row["chunk_index"] for row in existing.data} if existing.data else set()
    
    # Filter out already indexed chunks
    chunks_to_index = [c for c in chunks if c["index"] not in existing_indices]
    
    if not chunks_to_index:
        print(f"  Module {module_num} already fully indexed ({len(chunks)} chunks)")
        return {
            "module_num": module_num,
            "total_chunks": len(chunks),
            "indexed_chunks": 0,
            "skipped_chunks": len(chunks)
        }
    
    print(f"  Indexing {len(chunks_to_index)} new chunks (skipping {len(chunks) - len(chunks_to_index)} existing)")
    
    # Step 5: Generate embeddings
    print("  Step 4: Generating embeddings...")
    texts_to_embed = [c["text"] for c in chunks_to_index]
    embeddings = generate_embeddings(
        texts_to_embed,
        openai_client.api_key,
        model="text-embedding-3-small"  # Changed to enable vector indexing (1536 dims)
    )
    
    # Step 6: Store in Supabase
    print("  Step 5: Storing in Supabase...")
    records = []
    for i, chunk in enumerate(chunks_to_index):
        records.append({
            "course": course,
            "module_num": module_num,
            "chunk_index": chunk["index"],
            "chunk_text": chunk["text"],
            "embedding": embeddings[i],
            "metadata": {
                "start_char": chunk["start_char"],
                "end_char": chunk["end_char"],
                "source_file": str(pdf_path.name)
            }
        })
    
    # Insert in batches (Supabase has limits)
    batch_size = 100
    inserted = 0
    for i in range(0, len(records), batch_size):
        batch = records[i:i + batch_size]
        result = supabase.table("chunks").insert(batch).execute()
        inserted += len(result.data)
        print(f"    Inserted batch {i//batch_size + 1} ({len(batch)} chunks)")
    
    print(f"  [OK] Indexed {inserted} chunks for Module {module_num}")
    
    return {
        "module_num": module_num,
        "total_chunks": len(chunks),
        "indexed_chunks": inserted,
        "skipped_chunks": len(chunks) - len(chunks_to_index)
    }


def setup_supabase_index(
    course_dir: Path,
    supabase_url: str,
    supabase_key: str,
    modules: List[int] = None,
    chunk_size: int = 6000,
    overlap: int = 200
) -> Dict:
    """
    Setup Supabase index for CCVM_2 course modules.
    
    Args:
        course_dir: Course directory (e.g., courses/ccvm_2)
        supabase_url: Supabase project URL
        supabase_key: Supabase service role key
        modules: List of module numbers to index (None = all)
        chunk_size: Chunk size in characters
        overlap: Overlap between chunks
    
    Returns:
        Dictionary with indexing results
    """
    # Initialize clients
    supabase: Client = create_client(supabase_url, supabase_key)
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        raise ValueError("OPENAI_API_KEY not set in environment")
    openai_client = OpenAI(api_key=openai_key)
    
    # Find PDF files
    chapters_dir = course_dir / "source" / "chapters"
    if not chapters_dir.exists():
        raise FileNotFoundError(f"Chapters directory not found: {chapters_dir}")
    
    pdf_files = sorted(chapters_dir.glob("*.pdf"))
    if not pdf_files:
        raise FileNotFoundError(f"No PDF files found in {chapters_dir}")
    
    # Extract course name from directory (e.g., courses/ccvm_2 -> ccvm_2)
    course = course_dir.name
    
    # Filter by module numbers if specified
    if modules:
        pdf_files = [f for f in pdf_files if extract_module_number(f, course) in modules]
    
    print(f"Found {len(pdf_files)} PDF files to index")
    
    # Index each module
    results = []
    total_indexed = 0
    total_skipped = 0
    
    for pdf_path in pdf_files:
        try:
            result = index_module(
                pdf_path,
                supabase,
                openai_client,
                course_dir,
                course,
                chunk_size=chunk_size,
                overlap=overlap
            )
            results.append(result)
            total_indexed += result["indexed_chunks"]
            total_skipped += result["skipped_chunks"]
        except Exception as e:
            print(f"  ERROR indexing {pdf_path.name}: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            continue
    
    print(f"\n{'='*60}")
    print("Indexing Complete")
    print(f"{'='*60}")
    print(f"Modules processed: {len(results)}")
    print(f"Total chunks indexed: {total_indexed}")
    print(f"Total chunks skipped (already indexed): {total_skipped}")
    
    return {
        "modules_processed": len(results),
        "total_indexed": total_indexed,
        "total_skipped": total_skipped,
        "results": results
    }


def main():
    parser = argparse.ArgumentParser(description="Setup Supabase vector index for CCVM_2 modules")
    parser.add_argument("--course", default="ccvm_2", help="Course name (default: ccvm_2)")
    parser.add_argument("--supabase-url", help="Supabase project URL (or set SUPABASE_URL env var)")
    parser.add_argument("--supabase-key", help="Supabase service role key (or set SUPABASE_KEY env var)")
    parser.add_argument("--modules", nargs="+", type=int, help="Specific modules to index (e.g., 13 14 15)")
    parser.add_argument("--chunk-size", type=int, default=6000, help="Chunk size in characters")
    parser.add_argument("--overlap", type=int, default=200, help="Overlap between chunks")
    
    args = parser.parse_args()
    
    # Get Supabase credentials
    supabase_url = args.supabase_url or os.getenv("SUPABASE_URL")
    supabase_key = args.supabase_key or os.getenv("SUPABASE_KEY")
    
    if not supabase_url or not supabase_key:
        print("Error: Supabase URL and key required", file=sys.stderr)
        print("Set SUPABASE_URL and SUPABASE_KEY environment variables or use --supabase-url and --supabase-key", file=sys.stderr)
        sys.exit(1)
    
    # Determine course directory
    workspace_root = Path(__file__).parent.parent.parent.parent
    course_dir = workspace_root / "courses" / args.course
    
    if not course_dir.exists():
        print(f"Error: Course directory not found: {course_dir}", file=sys.stderr)
        sys.exit(1)
    
    try:
        results = setup_supabase_index(
            course_dir=course_dir,
            supabase_url=supabase_url,
            supabase_key=supabase_key,
            modules=args.modules,
            chunk_size=args.chunk_size,
            overlap=args.overlap
        )
        
        # Save results
        results_file = course_dir / "tmp" / "short_answer_generation" / "indexing_results.json"
        results_file.parent.mkdir(parents=True, exist_ok=True)
        results_file.write_text(json.dumps(results, indent=2), encoding='utf-8')
        print(f"\nResults saved to: {results_file}")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
