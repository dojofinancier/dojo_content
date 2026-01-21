#!/usr/bin/env python3
"""
Chunk long text documents into manageable pieces.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from datetime import datetime


def get_file_hash(file_path: Path) -> str:
    """Calculate SHA256 hash of a file."""
    sha256_hash = hashlib.sha256()
    with open(file_path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def chunk_text(input_file: str, output_dir: str, chunk_size: int = 2000, overlap: int = 200, use_cache: bool = True) -> dict:
    """
    Split text into chunks with overlap for context preservation, with optional caching.
    
    Args:
        input_file: Path to input text file
        output_dir: Directory to save chunks
        chunk_size: Target size for each chunk (characters)
        overlap: Number of characters to overlap between chunks
        use_cache: If True, use cached chunks if source file and parameters haven't changed
        
    Returns:
        Dictionary with chunking results
    """
    input_path = Path(input_file)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")
    
    metadata_file = output_dir / "chunks_metadata.json"
    
    # Check cache if enabled
    if use_cache and metadata_file.exists():
        try:
            # Load existing metadata
            with open(metadata_file, 'r', encoding='utf-8') as f:
                cached_metadata = json.load(f)
            
            # Check if source file hash and parameters match
            if "source_file_hash" in cached_metadata:
                current_hash = get_file_hash(input_path)
                if (current_hash == cached_metadata["source_file_hash"] and
                    cached_metadata.get("chunk_size") == chunk_size and
                    cached_metadata.get("overlap") == overlap):
                    # Verify chunk files exist
                    chunks_exist = all(
                        Path(chunk["file"]).exists()
                        for chunk in cached_metadata.get("chunks", [])
                    )
                    if chunks_exist:
                        print(f"Using cached chunks for {input_path.name}")
                        print(f"Metadata file: {metadata_file}")
                        return cached_metadata
        except Exception as e:
            # If cache check fails, proceed with chunking
            print(f"Cache check failed, re-chunking: {e}", file=sys.stderr)
    
    # Calculate file hash for cache invalidation
    file_hash = get_file_hash(input_path)
    
    # Read text
    text = input_path.read_text(encoding='utf-8')
    
    # Split into chunks
    chunks = []
    start = 0
    chunk_num = 0
    
    while start < len(text):
        end = start + chunk_size
        
        # Try to break at paragraph boundary
        if end < len(text):
            # Look for paragraph break near the end
            for i in range(end, max(start + chunk_size - 500, start), -1):
                if i < len(text) and text[i] == '\n' and (i == 0 or text[i-1] == '\n'):
                    end = i
                    break
        
        chunk_text = text[start:end].strip()
        if chunk_text:
            chunk_num += 1
            chunk_file = output_dir / f"chunk_{chunk_num:04d}.txt"
            chunk_file.write_text(chunk_text, encoding='utf-8')
            chunks.append({
                "chunk_id": chunk_num,
                "file": str(chunk_file),
                "start_char": start,
                "end_char": end,
                "length": len(chunk_text)
            })
        
        # Move start position with overlap
        start = end - overlap if end < len(text) else end
    
    # Save metadata
    metadata = {
        "source_file": str(input_path),
        "source_file_hash": file_hash,
        "chunking_timestamp": datetime.now().isoformat(),
        "total_chunks": len(chunks),
        "chunk_size": chunk_size,
        "overlap": overlap,
        "chunks": chunks
    }
    
    metadata_file = output_dir / "chunks_metadata.json"
    metadata_file.write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    
    print(f"Created {len(chunks)} chunks")
    print(f"Metadata saved to: {metadata_file}")
    
    return metadata


def main():
    parser = argparse.ArgumentParser(description="Chunk text into manageable pieces")
    parser.add_argument("--input", required=True, help="Path to input text file")
    parser.add_argument("--output", default=".tmp/chunks", help="Output directory for chunks")
    parser.add_argument("--chunk-size", type=int, default=2000, help="Target chunk size in characters")
    parser.add_argument("--overlap", type=int, default=200, help="Overlap between chunks in characters")
    parser.add_argument("--no-cache", action="store_true", help="Disable caching and force re-chunking")
    
    args = parser.parse_args()
    
    try:
        chunk_text(args.input, args.output, args.chunk_size, args.overlap, use_cache=not args.no_cache)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

