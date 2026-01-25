import sqlite3
import os
import sys
import re

# Add project root to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.config import settings
from app.logger import get_logger

logger = get_logger()

# Patterns to DELETE
BAD_STARTIG_PHRASES = [
    "User wants to", 
    "User chose", 
    "Proceeding with", 
    "User selected",
    "User decided",
    "Agreed to",
    "Confirmed that"
]

BAD_SUBSTRINGS = [
    "option A", 
    "option B", 
    "option C",
    "confirm", 
    "next steps", 
    "deliverables", 
    "timeline",
    "plan is to"
]

def clean_memories(project_dir):
    db_path = os.path.join(project_dir, "project.sqlite3")
    if not os.path.exists(db_path):
        print(f"No database found at {db_path}")
        return

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    
    # Select all potential candidates
    cur.execute("SELECT id, content FROM organic_memories WHERE type IN ('fact', 'decision') AND is_active=1")
    rows = cur.fetchall()
    
    to_delete = []
    
    for mid, content in rows:
        content_lower = content.lower()
        should_delete = False
        
        # Check starting phrases
        for phrase in BAD_STARTIG_PHRASES:
            if content.lower().startswith(phrase.lower()):
                should_delete = True
                break
                
        # Check substrings
        if not should_delete:
            for sub in BAD_SUBSTRINGS:
                if sub.lower() in content_lower:
                    should_delete = True
                    break
        
        if should_delete:
            to_delete.append((mid, content))

    # Execute deletion
    if to_delete:
        print(f"Found {len(to_delete)} polluted memories to delete:")
        for mid, content in to_delete:
            print(f"  [DELETE] {mid}: {content}")
            # Soft delete preferable as per core logic (is_active=0), but user asked for cleanup.
            # Core uses is_active. Let's do hard delete to really clean up or soft delete?
            # User said "Delete or ignore... soft delete flag or exclude".
            # The schema allows soft delete. Let's do soft delete to be safe, or hard delete if we want to shrink DB.
            # Let's do Hard Delete to truly purge pollution as requested "Clean up".
            cur.execute("DELETE FROM organic_memories WHERE id = ?", (mid,))
        
        conn.commit()
        print("Cleanup complete.")
    else:
        print("No polluted memories found.")
        
    conn.close()

if __name__ == "__main__":
    # Use default project if not specified
    # We need to find where the data is.
    # Check args or use settings.data_dir/projects_default
    
    target_dir = settings.data_dir
    # If using project manager layout, it might be in data/projects/default
    # Let's try to detect or use the arg
    
    if len(sys.argv) > 1:
        target_dirs = [sys.argv[1]]
    else:
        # Check for projects/ directory
        projects_base = os.path.join(settings.data_dir, "projects")
        if os.path.exists(projects_base):
            target_dirs = [os.path.join(projects_base, d) for d in os.listdir(projects_base) 
                          if os.path.isdir(os.path.join(projects_base, d))]
        else:
            target_dirs = [settings.data_dir]

    for target_dir in target_dirs:
        print(f"\n--- Processing project at: {target_dir} ---")
        clean_memories(target_dir)
