"""
Encrypt Database Script
Iterates through all sensitive tables and encrypts content using the configured ENCRYPTION_KEY.
Usage: python scripts/encrypt_db.py
"""
import sqlite3
import shutil
import os
import sys

# Ensure we can import app modules
sys.path.append(os.getcwd())

from app.config import settings
from app.display import print_step, print_error
try:
    from app.security import crypto
except ImportError:
    print("Security module not found. Please ensure dependencies are installed.")
    sys.exit(1)

def migrate_all():
    print_step("Initialization", "Checking configuration...")
    
    if not settings.encryption_key:
        print_error("Aborted", "ENCRYPTION_KEY not set in environment.")
        return

    # Find all project databases
    projects_base = os.path.join(settings.data_dir, "projects")
    if os.path.exists(projects_base):
        target_dirs = [os.path.join(projects_base, d) for d in os.listdir(projects_base) 
                      if os.path.isdir(os.path.join(projects_base, d))]
    else:
        target_dirs = [settings.data_dir]

    for target_dir in target_dirs:
        print(f"\n--- Migrating project at: {target_dir} ---")
        db_path = os.path.join(target_dir, "project.sqlite3")
        if os.path.exists(db_path):
            migrate_db(db_path)
        else:
            print(f"Skipping: No database at {db_path}")

def migrate_db(db_path):
    # 1. Backup
    backup_path = db_path + ".bak"
    print_step("Backup", f"Creating backup at {backup_path}...")
    shutil.copy2(db_path, backup_path)

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # 2. Encrypt Messages
        print_step("Migration", "Encrypting 'messages' table...")
        cursor.execute("SELECT id, content FROM messages")
        rows = cursor.fetchall()
        
        count = 0
        for row_id, content in rows:
            if not content: continue
            # Check if likely already encrypted
            if content.startswith("gAAAAA"):
                continue
                
            encrypted = crypto.encrypt(content)
            cursor.execute("UPDATE messages SET content=? WHERE id=?", (encrypted, row_id))
            count += 1
        print(f"  Updated {count} messages.")

        # 3. Encrypt Organic Memories
        print_step("Migration", "Encrypting 'organic_memories' table...")
        cursor.execute("SELECT id, content FROM organic_memories")
        rows = cursor.fetchall()
        
        count = 0
        for row_id, content in rows:
            if not content: continue
            if content.startswith("gAAAAA"):
                continue
            
            encrypted = crypto.encrypt(content)
            cursor.execute("UPDATE organic_memories SET content=? WHERE id=?", (encrypted, row_id))
            count += 1
        print(f"  Updated {count} memories.")

        # 4. Encrypt Summaries
        print_step("Migration", "Encrypting 'summaries' table...")
        cursor.execute("SELECT conversation_id, summary FROM summaries")
        rows = cursor.fetchall()
        
        count = 0
        for cid, summary in rows:
            if not summary: continue
            if summary.startswith("gAAAAA"):
                continue
                
            encrypted = crypto.encrypt(summary)
            cursor.execute("UPDATE summaries SET summary=? WHERE conversation_id=?", (encrypted, cid))
            count += 1
        print(f"  Updated {count} summaries.")

        conn.commit()
        print_step("Success", f"Database encryption complete for {os.path.basename(os.path.dirname(db_path))}")
        
    except Exception as e:
        conn.rollback()
        print_error("Failed", f"Migration failed: {e}")
        print("Restoring backup...")
        shutil.copy2(backup_path, db_path)
    finally:
        conn.close()

if __name__ == "__main__":
    migrate_all()
