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

def migrate_db():
    print_step("Initialization", "Checking configuration...")
    
    if not settings.encryption_key:
        print_error("Aborted", "ENCRYPTION_KEY not set in environment.")
        return

    db_path = os.path.join(settings.data_dir, "project.sqlite3")
    if not os.path.exists(db_path):
        print_error("Not Found", f"Database not found at {db_path}")
        return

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
            # Check if likely already encrypted (Fernet tokens start with gAAAAA and are base64)
            if content.startswith("gAAAAA"):
                continue
                
            encrypted = crypto.encrypt(content)
            cursor.execute("UPDATE messages SET content=? WHERE id=?", (encrypted, row_id))
            count += 1
            if count % 100 == 0:
                print(f"  Processed {count} messages...")
        print(f"  Updated {count} messages.")

        # 3. Encrypt Organic Memories
        print_step("Migration", "Encrypting 'organic_memories' table...")
        cursor.execute("SELECT id, content FROM organic_memories")
        rows = cursor.fetchall()
        
        count = 0
        for row_id, content in rows:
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
            if summary.startswith("gAAAAA"):
                continue
                
            encrypted = crypto.encrypt(summary)
            cursor.execute("UPDATE summaries SET summary=? WHERE conversation_id=?", (encrypted, cid))
            count += 1
        print(f"  Updated {count} summaries.")

        conn.commit()
        print_step("Success", "Database encryption complete.")
        
    except Exception as e:
        conn.rollback()
        print_error("Failed", f"Migration failed: {e}")
        print("Restoring backup...")
        shutil.copy2(backup_path, db_path)

if __name__ == "__main__":
    migrate_db()
