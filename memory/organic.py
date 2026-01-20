from __future__ import annotations
import os
from typing import List
from langchain_community.vectorstores import FAISS
from langchain_openai import OpenAIEmbeddings
from app.logger import get_logger
from memory.core import MemoryStore

logger = get_logger()

class OrganicMemory:
    """
    Organic Memory system for storing and retrieving distinct facts/learnings.
    Combines SQLite (via MemoryStore) for persistence and FAISS for semantic search.
    """
    
    def __init__(self, project_dir: str, openai_api_key: str, store: MemoryStore):
        self.project_dir = project_dir
        self.index_dir = os.path.join(project_dir, "memory_faiss")
        self.store = store
        
        from app.config import settings
        self.embeddings = OpenAIEmbeddings(
            api_key=openai_api_key, 
            model=settings.embedding_model
        )
        
        # Ensure index exists or rebuild from DB
        self._load_or_rebuild()

    def _load_or_rebuild(self, force_rebuild: bool = False):
        """Load FAISS index or rebuild from SQLite if missing or forced."""
        if os.path.exists(self.index_dir) and not force_rebuild:
            try:
                self.vs = FAISS.load_local(self.index_dir, self.embeddings, allow_dangerous_deserialization=True)
                logger.debug("Loaded organic memory index")
                return
            except Exception as e:
                logger.warning(f"Failed to load organic memory index: {e}, rebuilding...")
        
        # Rebuild from DB (Source of Truth)
        memories = self.store.get_all_memories()
        if memories:
            logger.info(f"Rebuilding organic memory index from {len(memories)} items")
            self.vs = FAISS.from_texts(memories, self.embeddings)
        else:
            # Empty index placeholder
            self.vs = FAISS.from_texts(["(empty)"], self.embeddings)
        
        # Save fresh index
        self.vs.save_local(self.index_dir)

    def add_memory(
        self, 
        content: str, 
        source: str = "agent", 
        mem_type: str = "fact",
        importance: int = 3,
        expires_at: str = None
    ):
        """
        Add a new memory to DB and Vector Store.
        Filters out known system artifacts/onboarding text.
        """
        # Blocklist for system/assistant identity text
        FORBIDDEN_PHRASES = [
            "The Assistant is a Social Media Agent",
            "The Assistant works with",
            "Approach is Observe",
            "What I need to start",
            "I can draft social content",
            "I am your",
            "The Assistant needs to know"
        ]
        
        for phrase in FORBIDDEN_PHRASES:
            if phrase.lower() in content.lower():
                logger.debug(f"Blocked system memory: {content[:50]}...")
                return

        # 1. Add to SQLite (Source of Truth)
        self.store.add_organic_memory(
            content, 
            source=source, 
            mem_type=mem_type, 
            importance=importance, 
            expires_at=expires_at
        )
        
        # 2. Add to Vector Store
        self.vs.add_texts([content])
        self.vs.save_local(self.index_dir)
        logger.info(f"Added organic memory: {content[:30]}...")

    def search(self, query: str, k: int = 3) -> List[str]:
        """Search for relevant memories."""
        results = self.vs.similarity_search(query, k=k)
        # Filter empty placeholder
        return [doc.page_content for doc in results if doc.page_content != "(empty)"]

    def forget_memory(self, content: str) -> bool:
        """
        Forget a specific memory by content.
        Deletes from SQLite and rebuilds the FAISS index.
        """
        deleted = self.store.delete_organic_memory(content)
        if deleted:
            logger.info(f"Forgot memory: {content[:30]}...")
            self._load_or_rebuild(force_rebuild=True)
            return True
        return False

    def forget_memory_by_id(self, mem_id: int) -> bool:
        """
        Forget a memory by ID (CLI).
        """
        deleted = self.store.delete_memory_by_id(mem_id)
        if deleted:
            logger.info(f"Forgot memory ID: {mem_id}")
            self._load_or_rebuild(force_rebuild=True)
            return True
        return False
