#!/usr/bin/env python3
"""
CLI wrapper for backward compatibility.
Redirects to core/cli.py
"""
import sys
from pathlib import Path

# Add core to path
core_dir = Path(__file__).parent / "core"
sys.path.insert(0, str(core_dir))

# Import and run the actual CLI
from cli import main

if __name__ == "__main__":
    main()
