#!/usr/bin/env python3
"""
Check the status of practice exam generation.
"""

import json
from pathlib import Path

def check_status():
    exam_dir = Path(".tmp/exam_generation")
    if not exam_dir.exists():
        print("No exam generation directory found. Process hasn't started.")
        return
    
    chapters = sorted([d for d in exam_dir.iterdir() if d.is_dir() and d.name.startswith("chapter_")])
    
    print("=" * 60)
    print("PRACTICE EXAM GENERATION STATUS")
    print("=" * 60)
    
    completed = 0
    in_progress = 0
    failed = 0
    total_approved = 0
    
    for chapter_dir in chapters:
        chapter_num = chapter_dir.name.replace("chapter_", "")
        final_file = chapter_dir / "approved_questions_final.json"
        
        if final_file.exists():
            with open(final_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            approved = data.get("total", 0)
            required = data.get("required", 0)
            attempts = data.get("attempts", 0)
            
            if approved >= required:
                status = "[OK] COMPLETE"
                completed += 1
                total_approved += approved
            elif approved > 0:
                status = f"[PARTIAL] {approved}/{required}"
                failed += 1
                total_approved += approved
            else:
                status = "[FAILED] 0 questions"
                failed += 1
            
            print(f"Chapter {chapter_num:>2}: {status:25} | Approved: {approved:>2}/{required:<2} | Attempts: {attempts}")
        else:
            # Check if there are any attempt files
            attempts = len(list(chapter_dir.glob("attempt_*_pipeline")))
            if attempts > 0:
                status = "[IN PROGRESS]"
                in_progress += 1
                print(f"Chapter {chapter_num:>2}: {status:25} | Attempts: {attempts}")
            else:
                status = "[NOT STARTED]"
                print(f"Chapter {chapter_num:>2}: {status:25}")
    
    print("=" * 60)
    print(f"Summary:")
    print(f"  Completed: {completed}")
    print(f"  In Progress: {in_progress}")
    print(f"  Failed/Partial: {failed}")
    print(f"  Total Approved: {total_approved}")
    
    # Check for final exam
    exam_output = Path("exam")
    if exam_output.exists():
        json_files = list(exam_output.glob("json/practice_exam_*.json"))
        if json_files:
            print(f"\n[OK] Final exam exists: {json_files[0].name}")
        else:
            print("\n[INFO] No final exam exported yet")
    else:
        print("\n[INFO] Exam folder doesn't exist yet")

if __name__ == "__main__":
    check_status()
