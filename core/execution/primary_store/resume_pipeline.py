#!/usr/bin/env python3
"""
Resume PrimaryStore pipeline from last checkpoint.
Handles recovery from errors and allows resuming interrupted workflows.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))


def load_checkpoint(checkpoint_path: Path) -> Optional[Dict]:
    """Load pipeline checkpoint."""
    if not checkpoint_path.exists():
        return None
    
    try:
        with open(checkpoint_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Warning: Failed to load checkpoint: {e}", file=sys.stderr)
        return None


def save_checkpoint(checkpoint_path: Path, data: Dict):
    """Save pipeline checkpoint."""
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    with open(checkpoint_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def find_last_completed_element(syllabus_path: Path) -> Optional[str]:
    """Find the last element that was completed (status = covered or approved)."""
    if not syllabus_path.exists():
        return None
    
    with open(syllabus_path, 'r', encoding='utf-8') as f:
        syllabus_data = json.load(f)
    
    elements = syllabus_data.get("elements", [])
    
    # Find last completed element
    for element in reversed(elements):
        status = element.get("status", "todo")
        if status in ["covered", "approved"]:
            return element.get("element_id")
    
    return None


def get_next_element(syllabus_path: Path, last_completed: Optional[str] = None) -> Optional[Dict]:
    """Get the next element to process."""
    with open(syllabus_path, 'r', encoding='utf-8') as f:
        syllabus_data = json.load(f)
    
    elements = syllabus_data.get("elements", [])
    
    if last_completed:
        # Find element after last completed
        found = False
        for element in elements:
            if found:
                if element.get("status") not in ["covered", "approved"]:
                    return element
            elif element.get("element_id") == last_completed:
                found = True
    else:
        # Find first incomplete element
        for element in elements:
            if element.get("status") not in ["covered", "approved"]:
                return element
    
    return None


def main():
    parser = argparse.ArgumentParser(description="Resume PrimaryStore pipeline from checkpoint")
    parser.add_argument("--syllabus", required=True, help="Path to syllabus_elements.json")
    parser.add_argument("--checkpoint", help="Path to checkpoint file (optional)")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--stage", choices=["primarystore", "notes"], default="primarystore",
                       help="Pipeline stage to resume")
    parser.add_argument("--list", action="store_true", help="List pipeline status")
    parser.add_argument("--reset", help="Reset checkpoint for specific element (e.g., '1.1')")
    
    args = parser.parse_args()
    
    syllabus_path = Path(args.syllabus)
    
    if not syllabus_path.exists():
        print(f"Error: Syllabus file not found: {syllabus_path}", file=sys.stderr)
        sys.exit(1)
    
    # Default checkpoint path
    if not args.checkpoint:
        checkpoint_path = core_dir.parent / "courses" / args.course / "tmp" / "primary_store" / "checkpoint.json"
    else:
        checkpoint_path = Path(args.checkpoint)
    
    # Load checkpoint
    checkpoint = load_checkpoint(checkpoint_path)
    
    if args.list:
        # List status
        with open(syllabus_path, 'r', encoding='utf-8') as f:
            syllabus_data = json.load(f)
        
        elements = syllabus_data.get("elements", [])
        
        print(f"\nPipeline Status: {args.stage.upper()}")
        print("=" * 60)
        
        if checkpoint:
            print(f"Last checkpoint: {checkpoint.get('timestamp', 'unknown')}")
            print(f"Last completed: {checkpoint.get('last_completed_element', 'none')}")
            print(f"Current element: {checkpoint.get('current_element', 'none')}")
        else:
            print("No checkpoint found")
        
        # Count by status
        status_counts = {}
        for element in elements:
            status = element.get("status", "todo")
            status_counts[status] = status_counts.get(status, 0) + 1
        
        print(f"\nElement Status:")
        for status in ["todo", "in_progress", "covered", "partial", "needs_review", "approved"]:
            count = status_counts.get(status, 0)
            if count > 0:
                print(f"  {status:20s}: {count:3d}")
        
        # Find next element
        last_completed = checkpoint.get("last_completed_element") if checkpoint else None
        next_element = get_next_element(syllabus_path, last_completed)
        
        if next_element:
            print(f"\nNext element to process: {next_element.get('element_id')} - {next_element.get('title', '')[:50]}...")
        else:
            print("\n✓ All elements completed!")
        
        return
    
    if args.reset:
        # Reset checkpoint for specific element
        element_id = args.reset
        
        if checkpoint:
            # Remove element from checkpoint
            if checkpoint.get("current_element") == element_id:
                checkpoint["current_element"] = None
            if checkpoint.get("last_completed_element") == element_id:
                # Find previous completed element
                last_completed = find_last_completed_element(syllabus_path)
                checkpoint["last_completed_element"] = last_completed
        
        # Update element status in syllabus
        with open(syllabus_path, 'r', encoding='utf-8') as f:
            syllabus_data = json.load(f)
        
        elements = syllabus_data.get("elements", [])
        for element in elements:
            if element.get("element_id") == element_id:
                if args.stage == "primarystore":
                    element["status"] = "todo"
                elif args.stage == "notes":
                    element["status"] = "covered"  # Reset to covered so it can be re-processed
        
        with open(syllabus_path, 'w', encoding='utf-8') as f:
            json.dump(syllabus_data, f, indent=2, ensure_ascii=False)
        
        if checkpoint:
            save_checkpoint(checkpoint_path, checkpoint)
        
        print(f"✓ Reset element {element_id} to todo status")
        return
    
    # Resume pipeline
    last_completed = checkpoint.get("last_completed_element") if checkpoint else None
    next_element = get_next_element(syllabus_path, last_completed)
    
    if not next_element:
        print("✓ All elements completed! Nothing to resume.")
        return
    
    element_id = next_element.get("element_id")
    
    # Update checkpoint
    new_checkpoint = {
        "course": args.course,
        "stage": args.stage,
        "last_completed_element": last_completed,
        "current_element": element_id,
        "timestamp": datetime.now().isoformat(),
        "status": "in_progress"
    }
    
    save_checkpoint(checkpoint_path, new_checkpoint)
    
    print(f"Resuming pipeline from element {element_id}")
    print(f"Last completed: {last_completed or 'none'}")
    print(f"Checkpoint saved to: {checkpoint_path}")
    print(f"\nNext command:")
    
    if args.stage == "primarystore":
        print(f"  python core/execution/primary_store/discover_sources.py --element {element_id} ...")
    elif args.stage == "notes":
        print(f"  python core/execution/notes/generate_note.py --element {element_id} ...")


if __name__ == "__main__":
    main()
