#!/usr/bin/env python3
"""
Utility functions for PrimaryStore scripts:
- Lock file management (prevent concurrent execution)
- Model validation (ensure correct model usage)
"""

import os
import sys
import time
import atexit
from pathlib import Path
from typing import Optional
from datetime import datetime
import json

try:
    import psutil
    HAS_PSUTIL = True
except Exception:
    HAS_PSUTIL = False


# Default model configuration
DEFAULT_MODEL = "gpt-5-mini"
ALLOWED_MODELS = ["gpt-5-mini", "gpt-5", "text-embedding-3-small", "text-embedding-3-large"]
DEPRECATED_MODELS = ["gpt-4", "gpt-4o", "gpt-4-turbo", "gpt-4o-mini", "gpt-3.5-turbo"]


def validate_model(model: str, script_name: str) -> str:
    """
    Validate and normalize model name.
    
    Args:
        model: Model name to validate
        script_name: Name of the script for error messages
        
    Returns:
        Normalized model name
        
    Raises:
        ValueError: If model is deprecated or invalid
    """
    model_lower = model.lower()
    
    # Check if deprecated
    for deprecated in DEPRECATED_MODELS:
        if deprecated.lower() in model_lower:
            raise ValueError(
                f"[{script_name}] ERROR: Model '{model}' is deprecated. "
                f"Use '{DEFAULT_MODEL}' instead. Deprecated models are: {', '.join(DEPRECATED_MODELS)}"
            )
    
    # Normalize to default if not specified or if it's a variant
    if not model or model_lower in ["gpt-4o-mini", "gpt-4-mini", "mini"]:
        return DEFAULT_MODEL
    
    # Check if allowed
    if model_lower not in [m.lower() for m in ALLOWED_MODELS]:
        print(
            f"[{script_name}] WARNING: Model '{model}' not in allowed list. "
            f"Allowed: {', '.join(ALLOWED_MODELS)}. Using default '{DEFAULT_MODEL}'.",
            file=sys.stderr
        )
        return DEFAULT_MODEL
    
    return model


def check_model_before_api_call(model: str, script_name: str, allow_gpt5: bool = False) -> str:
    """
    Check and validate model before making an API call.
    Prints warning if using non-default model.
    
    Args:
        model: Model name to check
        script_name: Name of the script
        allow_gpt5: If True, allow gpt-5 (full model) for quality passes
        
    Returns:
        Validated model name
    """
    model_lower = model.lower()
    
    # Special case: allow gpt-5 for quality enrichment passes
    if allow_gpt5 and model_lower == "gpt-5":
        print(f"[{script_name}] INFO: Using model 'gpt-5' for quality enrichment (exceptional case)")
        return "gpt-5"
    
    validated = validate_model(model, script_name)
    
    if validated != DEFAULT_MODEL:
        print(
            f"[{script_name}] INFO: Using model '{validated}' (default is '{DEFAULT_MODEL}')",
            file=sys.stderr
        )
    else:
        print(f"[{script_name}] INFO: Using model '{validated}'")
    
    return validated


class LockFile:
    """Manages lock files to prevent concurrent script execution."""
    
    def __init__(self, lock_path: Path, script_name: str, timeout_seconds: int = 3600):
        """
        Initialize lock file manager.
        
        Args:
            lock_path: Path to lock file
            script_name: Name of the script
            timeout_seconds: Maximum age of lock file before considering it stale (default: 1 hour)
        """
        self.lock_path = Path(lock_path)
        self.script_name = script_name
        self.timeout_seconds = timeout_seconds
        self.acquired = False
    
    def acquire(self) -> bool:
        """
        Acquire lock file. Returns False if lock already exists and is not stale.
        
        Returns:
            True if lock acquired, False if already locked
        """
        # Check if lock exists
        if self.lock_path.exists():
            lock_info = ""
            lock_pid = None
            try:
                with open(self.lock_path, 'r', encoding='utf-8') as f:
                    lock_info = f.read()
                for line in lock_info.splitlines():
                    if line.startswith("PID:"):
                        try:
                            lock_pid = int(line.split(":", 1)[1].strip())
                        except ValueError:
                            lock_pid = None
                        break
            except Exception:
                lock_info = ""

            # Prefer PID-based checking when available
            if lock_pid and HAS_PSUTIL:
                if psutil.pid_exists(lock_pid):
                    print(
                        f"[{self.script_name}] ERROR: Script already running (PID {lock_pid}).",
                        file=sys.stderr
                    )
                    print(f"  Lock file: {self.lock_path}", file=sys.stderr)
                    if lock_info:
                        print(f"  Lock info: {lock_info[:200]}", file=sys.stderr)
                    return False
                else:
                    print(
                        f"[{self.script_name}] WARNING: Stale lock file (PID {lock_pid} not running). Removing...",
                        file=sys.stderr
                    )
                    try:
                        self.lock_path.unlink()
                    except Exception as e:
                        print(
                            f"[{self.script_name}] ERROR: Failed to remove stale lock: {e}",
                            file=sys.stderr
                        )
                        return False
            else:
                # Fallback to age-based stale lock detection
                lock_age = time.time() - self.lock_path.stat().st_mtime
                if lock_age > self.timeout_seconds:
                    print(
                        f"[{self.script_name}] WARNING: Found stale lock file (age: {lock_age:.0f}s > {self.timeout_seconds}s). Removing...",
                        file=sys.stderr
                    )
                    try:
                        self.lock_path.unlink()
                    except Exception as e:
                        print(
                            f"[{self.script_name}] ERROR: Failed to remove stale lock: {e}",
                            file=sys.stderr
                        )
                        return False
                else:
                    # Read lock info
                    if lock_info:
                        print(
                            f"[{self.script_name}] ERROR: Script already running (lock file exists).",
                            file=sys.stderr
                        )
                        print(f"  Lock file: {self.lock_path}", file=sys.stderr)
                        print(f"  Lock info: {lock_info[:200]}", file=sys.stderr)
                        print(
                            f"  If you're sure the script is not running, delete the lock file manually.",
                            file=sys.stderr
                        )
                    return False
        
        # Create lock file
        try:
            self.lock_path.parent.mkdir(parents=True, exist_ok=True)
            lock_info = f"Script: {self.script_name}\n"
            lock_info += f"PID: {os.getpid()}\n"
            lock_info += f"Started: {datetime.now().isoformat()}\n"
            lock_info += f"Lock timeout: {self.timeout_seconds}s\n"
            
            with open(self.lock_path, 'w') as f:
                f.write(lock_info)
            
            self.acquired = True
            
            # Register cleanup on exit
            atexit.register(self.release)
            
            return True
        except Exception as e:
            print(
                f"[{self.script_name}] ERROR: Failed to create lock file: {e}",
                file=sys.stderr
            )
            return False
    
    def release(self):
        """Release lock file."""
        if self.acquired and self.lock_path.exists():
            try:
                self.lock_path.unlink()
                self.acquired = False
            except Exception as e:
                print(
                    f"[{self.script_name}] WARNING: Failed to remove lock file: {e}",
                    file=sys.stderr
                )
    
    def __enter__(self):
        """Context manager entry."""
        if not self.acquire():
            raise RuntimeError(f"Could not acquire lock. Script may already be running.")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.release()


def get_lock_path(script_name: str, output_dir: Optional[Path] = None) -> Path:
    """
    Get lock file path for a script.
    
    Args:
        script_name: Name of the script (e.g., "parse_syllabus")
        output_dir: Optional output directory (defaults to tmp/primary_store)
        
    Returns:
        Path to lock file
    """
    if output_dir:
        lock_dir = output_dir
    else:
        # Default to tmp/primary_store
        core_dir = Path(__file__).parent.parent.parent
        lock_dir = core_dir.parent / "courses" / "erci" / "tmp" / "primary_store"
    
    lock_dir.mkdir(parents=True, exist_ok=True)
    return lock_dir / f".{script_name}.lock"


def normalize_sub_points(sub_points_value) -> list:
    """Normalize sub_points to a list of strings."""
    if sub_points_value is None:
        return []
    if isinstance(sub_points_value, list):
        return [sp for sp in sub_points_value if sp]
    if isinstance(sub_points_value, str):
        value = sub_points_value.strip()
        if value.startswith("[") and value.endswith("]"):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return [sp for sp in parsed if sp]
            except Exception:
                pass
        return [value] if value else []
    return []


def ensure_utf8_output() -> None:
    """Ensure stdout/stderr use UTF-8 to avoid mojibake on Windows consoles."""
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
