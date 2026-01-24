"""
Organic Memory (Long-term)
Handles storage and retrieval of long-term memories using ProjectDB.
"""
from typing import List, Dict, Any, Optional
from datetime import datetime
from app.logger import get_logger
from app.db import get_project_db
from app.context import get_project_dir

logger = get_logger()

class OrganicMemory:
    def __init__(self):
        pass
        
    def _get_db(self):
        project_dir = get_project_dir()
        if not project_dir: return None
        return get_project_db(project_dir)

    def search(self, query: str, k: int = 5) -> List[str]:
        """
        Search long-term memory.
        Currently uses SQL LIKE for simplicity, can upgrade to FTS or Embeddings.
        """
        db = self._get_db()
        if not db: return []
        
        try:
            conn = db.connect()
            # Simple keyword match
            # In production, use FTS5 if enabled or Vector Store
            term = f"%{query}%"
            cur = conn.execute("""
                SELECT content FROM organic_memories 
                WHERE content LIKE ? 
                ORDER BY created_at DESC 
                LIMIT ?
            """, (term, k))
            rows = cur.fetchall()
            conn.close()
            
            # If no results, maybe return random recent memories?
            if not rows:
                conn = db.connect()
                cur = conn.execute("SELECT content FROM organic_memories ORDER BY created_at DESC LIMIT 2")
                rows = cur.fetchall()
                conn.close()
                
            return [r[0] for r in rows]
        except Exception as e:
            logger.error(f"Organic search failed: {e}")
            return []

    def add(self, text: str, metadata: Dict[str, Any] = None):
        """Add memory."""
        db = self._get_db()
        if not db: return
        
        try:
            conn = db.connect()
            conn.execute("INSERT INTO organic_memories (content, created_at) VALUES (?, ?)", 
                         (text, datetime.now().isoformat()))
            conn.commit()
            conn.close()
            logger.info(f"Added organic memory: {text[:30]}...")
        except Exception as e:
            logger.error(f"Organic add failed: {e}")
