# Extract Text from PDF

## Goal
Extract clean, structured text from PDF files (chapters or textbooks) for content generation.

## Inputs
- PDF file path
- Output directory: `.tmp/extracted_text/`

## Process

1. **Load PDF**
   - Use PyPDF2 or pdfplumber library
   - Handle encrypted PDFs (prompt for password if needed)
   - Detect PDF version and structure

2. **Extract Text**
   - Extract text from all pages
   - Preserve paragraph structure where possible
   - Handle multi-column layouts
   - Extract text from tables (if present)

3. **Clean Text**
   - Remove excessive whitespace
   - Fix encoding issues
   - Preserve line breaks for structure
   - Remove headers/footers if detected

4. **Handle Special Cases**
   - **OCR needed**: If text extraction fails, note that OCR is required (future enhancement)
   - **Images/Figures**: Note presence, extract captions if available
   - **Tables**: Convert to structured format or markdown
   - **Footnotes**: Preserve or extract separately

5. **Save Output**
   - Save to: `.tmp/extracted_text/<original_filename>.txt`
   - Include metadata: page count, extraction method, timestamp

## Outputs
- Clean text file: `.tmp/extracted_text/<filename>.txt`
- Metadata file: `.tmp/extracted_text/<filename>_metadata.json`

## Tools/Scripts
- `execution/extract_pdf_text.py` - Main extraction script

## Edge Cases
- **Encrypted PDFs**: Prompt for password or skip with error
- **Scanned PDFs**: Note that OCR is needed (future enhancement)
- **Corrupted PDFs**: Handle gracefully, report error
- **Very large PDFs**: Process in chunks if memory is an issue
- **Mixed content**: Handle text, images, tables appropriately

## Error Handling
- If extraction fails completely: return error, don't proceed
- If partial extraction: warn user, proceed with available text
- Log all errors for debugging

## Notes
- Text quality is critical for question generation
- Preserve structure (paragraphs, sections) when possible
- All extracted text goes to `.tmp/` directory

