"""
Check Generation Status

Quick script to check if article generation is complete or still running.

Usage:
    python core/execution/seo_articles/check_generation_status.py --course negp
"""

import argparse
import json
from pathlib import Path
from datetime import datetime

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False


def check_status(course: str, base_path: Path):
    """Check generation status for a course."""
    output_dir = base_path / 'courses' / course / 'output' / 'seo_articles'
    
    print(f"\n{'='*70}")
    print(f"Generation Status: {course.upper()}")
    print(f"{'='*70}\n")
    
    # Check for lock file
    lock_path = output_dir / f'.generate_articles_{course}.lock'
    if lock_path.exists():
        try:
            with open(lock_path, 'r', encoding='utf-8') as f:
                lock_data = json.load(f)
            
            pid = lock_data.get('pid')
            timestamp = lock_data.get('timestamp')
            start_time = datetime.fromisoformat(timestamp)
            runtime = datetime.now() - start_time
            
            # Check if process is running
            is_running = False
            if PSUTIL_AVAILABLE:
                try:
                    process = psutil.Process(pid)
                    is_running = process.is_running()
                except psutil.NoSuchProcess:
                    is_running = False
            
            if is_running:
                print(f"[!] STATUS: RUNNING")
                print(f"   Process ID: {pid}")
                print(f"   Started: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
                print(f"   Runtime: {runtime}")
                print(f"   Lock file: {lock_path}")
            else:
                print(f"[!] STATUS: STALE LOCK (process not running)")
                print(f"   Lock file exists but process {pid} is not running")
                print(f"   Started: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
                print(f"   You can safely delete: {lock_path}")
        except Exception as e:
            print(f"[!] STATUS: LOCK FILE EXISTS (could not read: {e})")
    else:
        print("[OK] STATUS: NOT RUNNING (no lock file)")
    
    # Check for completion marker
    completion_markers = sorted(output_dir.glob('.generation_complete_*.txt'), reverse=True)
    if completion_markers:
        latest_marker = completion_markers[0]
        try:
            with open(latest_marker, 'r', encoding='utf-8') as f:
                content = f.read()
            print(f"\n[OK] LAST COMPLETION:")
            print(f"   {latest_marker.name}")
            print(f"   {content}")
        except Exception as e:
            print(f"\n[!] Completion marker found but could not read: {e}")
    else:
        print("\n[!] No completion marker found")
    
    # Check for output file
    output_path = output_dir / f'articles_{course}.json'
    if output_path.exists():
        try:
            with open(output_path, 'r', encoding='utf-8') as f:
                articles = json.load(f)
            print(f"\n[OK] OUTPUT FILE:")
            print(f"   {output_path}")
            print(f"   Articles: {len(articles)}")
            if articles:
                last_modified = datetime.fromtimestamp(output_path.stat().st_mtime)
                print(f"   Last modified: {last_modified.strftime('%Y-%m-%d %H:%M:%S')}")
        except Exception as e:
            print(f"\n[!] Output file exists but could not read: {e}")
    else:
        print(f"\n[!] Output file not found: {output_path}")
    
    # Check for cost logs
    cost_logs = sorted(output_dir.glob('cost_log_*.json'), reverse=True)
    if cost_logs:
        latest_log = cost_logs[0]
        try:
            with open(latest_log, 'r', encoding='utf-8') as f:
                log_data = json.load(f)
            # Cost structure: {"costs": {"total": 0.11061743}, "tokens": {...}}
            costs = log_data.get('costs', {})
            total_cost = costs.get('total', 0)
            tokens = log_data.get('tokens', {})
            
            print(f"\n[OK] COST LOG:")
            print(f"   {latest_log.name}")
            print(f"   Total cost: ${total_cost:.6f}")
            if tokens:
                total_tokens = tokens.get('total', 0)
                print(f"   Total tokens: {total_tokens:,}")
                # Show breakdown if available
                if tokens.get('gpt5_mini_input', 0) > 0 or tokens.get('gpt5_mini_output', 0) > 0:
                    mini_input = tokens.get('gpt5_mini_input', 0)
                    mini_output = tokens.get('gpt5_mini_output', 0)
                    mini_input_cost = costs.get('gpt5_mini_input', 0)
                    mini_output_cost = costs.get('gpt5_mini_output', 0)
                    print(f"   GPT-5-mini: {mini_input:,} in + {mini_output:,} out = ${mini_input_cost + mini_output_cost:.6f}")
        except Exception as e:
            print(f"\n[!] Cost log found but could not read: {e}")
    
    print(f"\n{'='*70}\n")


def main():
    parser = argparse.ArgumentParser(description='Check article generation status')
    parser.add_argument('--course', required=True, help='Course name (ccvm_1, ccvm_2, negp)')
    parser.add_argument('--base-path', help='Base path to project')
    
    args = parser.parse_args()
    
    # Determine base path
    if args.base_path:
        base_path = Path(args.base_path)
    else:
        script_path = Path(__file__).resolve()
        base_path = script_path.parent.parent.parent.parent
    
    check_status(args.course, base_path)


if __name__ == '__main__':
    main()
