"""
Reusable Lock File Utility

Prevents concurrent execution of scripts that make API calls or write files.
Use this module in any script that could cause duplicate costs or race conditions.

Usage:
    from core.execution.common.lock_file import LockFile
    
    lock = LockFile(lock_path=output_dir / '.script_name.lock', script_name='my_script')
    if not lock.acquire():
        print(lock.error_message)
        sys.exit(1)
    
    # ... do work ...
    
    # Lock is automatically released on exit via atexit
"""

import atexit
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

# Try to import psutil for process checking
try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False


class LockFile:
    """
    Lock file manager to prevent concurrent script execution.
    
    Features:
    - Checks if another instance is running
    - Creates lock file with PID and timestamp
    - Automatically removes lock on exit (via atexit)
    - Handles stale locks (process died but lock remains)
    """
    
    def __init__(self, lock_path: Path, script_name: str = "unknown", context: Optional[dict] = None):
        """
        Initialize lock file manager.
        
        Args:
            lock_path: Path to lock file (e.g., output_dir / '.script_name.lock')
            script_name: Name of script (for error messages)
            context: Optional context dict (e.g., {'course': 'ccvm_2'}) to include in lock file
        """
        self.lock_path = Path(lock_path)
        self.script_name = script_name
        self.context = context or {}
        self.acquired = False
        self.error_message = None
    
    def check_lock(self) -> Tuple[bool, Optional[str]]:
        """
        Check if lock file exists and if process is still running.
        
        Returns:
            Tuple of (is_locked, error_message)
            - is_locked: True if another instance is running
            - error_message: Description of why it's locked (if locked)
        """
        if not self.lock_path.exists():
            return False, None
        
        try:
            with open(self.lock_path, 'r', encoding='utf-8') as f:
                lock_data = json.load(f)
            
            pid = lock_data.get('pid')
            timestamp = lock_data.get('timestamp')
            script = lock_data.get('script', 'unknown')
            context = lock_data.get('context', {})
            
            # Check if process is still running
            if PSUTIL_AVAILABLE:
                try:
                    process = psutil.Process(pid)
                    if process.is_running():
                        # Process is running - this is a real lock
                        start_time = datetime.fromisoformat(timestamp)
                        runtime = datetime.now() - start_time
                        
                        context_str = ", ".join(f"{k}={v}" for k, v in context.items()) if context else "none"
                        
                        return True, (
                            f"Another instance is already running!\n"
                            f"  Process ID: {pid}\n"
                            f"  Script: {script}\n"
                            f"  Context: {context_str}\n"
                            f"  Started: {start_time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                            f"  Runtime: {runtime}\n"
                            f"  Lock file: {self.lock_path}\n"
                            f"\nTo stop it, run: Stop-Process -Id {pid} -Force"
                        )
                except psutil.NoSuchProcess:
                    # Process doesn't exist - stale lock
                    return False, None
                except psutil.AccessDenied:
                    # Can't check process - assume it's running to be safe
                    return True, (
                        f"Lock file exists but cannot verify process status.\n"
                        f"  Lock file: {self.lock_path}\n"
                        f"  PID: {pid}\n"
                        f"  Started: {timestamp}\n"
                        f"\nIf you're sure no instance is running, delete the lock file:\n"
                        f"  Remove-Item '{self.lock_path}'"
                    )
            else:
                # psutil not available - check if it's our own process
                if pid == os.getpid():
                    # It's our own lock (shouldn't happen, but handle gracefully)
                    return False, None
                else:
                    # Can't verify - assume it's running to be safe
                    return True, (
                        f"Lock file exists (psutil not available for verification).\n"
                        f"  Lock file: {self.lock_path}\n"
                        f"  PID: {pid}\n"
                        f"  Started: {timestamp}\n"
                        f"\nIf you're sure no instance is running, delete the lock file:\n"
                        f"  Remove-Item '{self.lock_path}'\n"
                        f"\nOr install psutil for better lock checking: pip install psutil"
                    )
        except (json.JSONDecodeError, KeyError, ValueError):
            # Corrupted lock file - treat as stale
            return False, None
        
        return False, None
    
    def acquire(self) -> bool:
        """
        Acquire lock. Returns True if successful, False if another instance is running.
        
        Returns:
            True if lock acquired, False if another instance is running
        """
        # Check for existing lock
        is_locked, error_message = self.check_lock()
        if is_locked:
            self.error_message = error_message
            return False
        
        # Remove stale lock if it exists
        if self.lock_path.exists():
            try:
                self.lock_path.unlink()
            except Exception:
                pass  # Ignore errors
        
        # Create lock file
        lock_data = {
            'pid': os.getpid(),
            'timestamp': datetime.now().isoformat(),
            'script': self.script_name,
            'context': self.context
        }
        
        try:
            self.lock_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.lock_path, 'w', encoding='utf-8') as f:
                json.dump(lock_data, f, indent=2)
            
            # Register cleanup function
            atexit.register(self.release)
            
            self.acquired = True
            return True
        except Exception as e:
            self.error_message = f"Failed to create lock file: {e}"
            return False
    
    def release(self):
        """Release lock by removing lock file."""
        if self.lock_path.exists():
            try:
                self.lock_path.unlink()
            except Exception:
                pass  # Ignore errors during cleanup
        self.acquired = False
    
    def __enter__(self):
        """Context manager entry."""
        if not self.acquire():
            raise RuntimeError(f"Could not acquire lock: {self.error_message}")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.release()
        return False
