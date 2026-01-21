#!/usr/bin/env python3
"""
Extract text from PDF files.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from datetime import datetime

try:
    import pdfplumber
except ImportError:
    print("Error: pdfplumber not installed. Install with: pip install pdfplumber")
    sys.exit(1)


def get_file_hash(file_path: Path) -> str:
    """Calculate SHA256 hash of a file."""
    sha256_hash = hashlib.sha256()
    with open(file_path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def extract_text_from_pdf(pdf_path: str, output_dir: str, use_cache: bool = True) -> dict:
    """
    Extract text from PDF file with optional caching.
    
    Args:
        pdf_path: Path to input PDF file
        output_dir: Directory to save extracted text
        use_cache: If True, use cached extraction if PDF hasn't changed
        
    Returns:
        Dictionary with extraction results and metadata
    """
    pdf_path = Path(pdf_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")
    
    # Extract base filename
    base_name = pdf_path.stem
    text_output = output_dir / f"{base_name}.txt"
    metadata_output = output_dir / f"{base_name}_metadata.json"
    
    # Check cache if enabled
    if use_cache and text_output.exists() and metadata_output.exists():
        try:
            # Load existing metadata
            with open(metadata_output, 'r', encoding='utf-8') as f:
                cached_metadata = json.load(f)
            
            # Check if source file hash matches
            if "source_file_hash" in cached_metadata:
                current_hash = get_file_hash(pdf_path)
                if current_hash == cached_metadata["source_file_hash"]:
                    print(f"Using cached extraction for {pdf_path.name}")
                    print(f"Text file: {text_output}")
                    print(f"Metadata file: {metadata_output}")
                    return {
                        "success": True,
                        "text_file": str(text_output),
                        "metadata_file": str(metadata_output),
                        "metadata": cached_metadata,
                        "cached": True
                    }
        except Exception as e:
            # If cache check fails, proceed with extraction
            print(f"Cache check failed, re-extracting: {e}", file=sys.stderr)
    
    # Calculate file hash for cache invalidation
    file_hash = get_file_hash(pdf_path)
    
    extracted_text = []
    metadata = {
        "source_file": str(pdf_path),
        "source_file_hash": file_hash,
        "extraction_timestamp": datetime.now().isoformat(),
        "page_count": 0,
        "extraction_method": "pdfplumber",
        "errors": []
    }
    
    try:
        with pdfplumber.open(pdf_path) as pdf:
            metadata["page_count"] = len(pdf.pages)
            
            for page_num, page in enumerate(pdf.pages, 1):
                try:
                    text = page.extract_text()
                    if text:
                        extracted_text.append(f"--- Page {page_num} ---\n{text}\n")
                    else:
                        metadata["errors"].append(f"Page {page_num}: No text extracted (may be image-only)")
                except Exception as e:
                    metadata["errors"].append(f"Page {page_num}: {str(e)}")
        
        # Combine all text
        full_text = "\n".join(extracted_text)
        
        # Clean text
        full_text = clean_text(full_text)
        
        # Save text file
        text_output.write_text(full_text, encoding='utf-8')
        
        # Save metadata
        metadata_output.write_text(json.dumps(metadata, indent=2), encoding='utf-8')
        
        print(f"Extracted text from {metadata['page_count']} pages")
        print(f"Text saved to: {text_output}")
        print(f"Metadata saved to: {metadata_output}")
        
        return {
            "success": True,
            "text_file": str(text_output),
            "metadata_file": str(metadata_output),
            "metadata": metadata
        }
        
    except Exception as e:
        error_msg = f"Error extracting PDF: {str(e)}"
        print(error_msg, file=sys.stderr)
        metadata["errors"].append(error_msg)
        metadata_output.write_text(json.dumps(metadata, indent=2), encoding='utf-8')
        return {
            "success": False,
            "error": error_msg,
            "metadata": metadata
        }


def clean_text(text: str) -> str:
    """Clean extracted text."""
    # Remove excessive whitespace but preserve paragraph structure
    lines = text.split('\n')
    cleaned_lines = []
    for line in lines:
        cleaned = line.strip()
        if cleaned:
            cleaned_lines.append(cleaned)
        elif cleaned_lines and cleaned_lines[-1]:  # Preserve paragraph breaks
            cleaned_lines.append('')
    
    return '\n'.join(cleaned_lines)


def main():
    parser = argparse.ArgumentParser(description="Extract text from PDF files")
    parser.add_argument("--input", required=True, help="Path to input PDF file")
    parser.add_argument("--output", default=".tmp/extracted_text", help="Output directory for extracted text")
    parser.add_argument("--no-cache", action="store_true", help="Disable caching and force re-extraction")
    
    args = parser.parse_args()
    
    result = extract_text_from_pdf(args.input, args.output, use_cache=not args.no_cache)
    
    if not result["success"]:
        sys.exit(1)


if __name__ == "__main__":
    main()

