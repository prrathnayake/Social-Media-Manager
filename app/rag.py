"""
RAG (Retrieval-Augmented Generation) module for project-scoped document search.
Uses FAISS vector store with OpenAI embeddings for semantic search.
"""
from __future__ import annotations
import os
import hashlib
from typing import List
from langchain_community.vectorstores import FAISS
from langchain_openai import OpenAIEmbeddings
from langchain_community.docstore.document import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.config import settings
from app.logger import get_logger

# Initialize logger
logger = get_logger()


class ProjectRAG:
    """
    Project-scoped RAG (Retrieval-Augmented Generation) system.
    Each project has its own FAISS vector store for document retrieval.
    
    Attributes:
        project_dir: Directory path for the project
        index_dir: Directory where FAISS index is stored
        embeddings: OpenAI embeddings model for vectorization
    """
    
    def __init__(self, project_dir: str, openai_api_key: str):
        """
        Initialize the RAG (Retrieval-Augmented Generation) system for a project.
        
        This constructor sets up a project-scoped vector store using FAISS (Facebook
        AI Similarity Search). Each project has its own isolated RAG index stored in
        a subdirectory called "rag_faiss" within the project directory.
        
        The RAG system uses OpenAI's embedding model to convert text into high-dimensional
        vectors. These vectors are stored in a FAISS index, which enables fast similarity
        search. When a query is made, the system finds the most semantically similar
        documents to the query.
        
        The index is lazy-loaded: it's not created until first use (in _load_or_create).
        This allows the ProjectRAG instance to be created even if the index doesn't exist yet.
        
        Args:
            project_dir: Absolute or relative path to the project directory.
                        Example: "data/projects/myproject"
                        The RAG index will be stored at <project_dir>/rag_faiss/
            openai_api_key: Your OpenAI API key string. Required for generating embeddings.
                          The key is passed to OpenAIEmbeddings but not stored directly.
        
        Raises:
            Exception: If OpenAIEmbeddings initialization fails (invalid API key,
                      network error, etc.)
        
        Side Effects:
            - Initializes OpenAIEmbeddings instance
            - Sets up paths for index storage
            - Logs initialization
        
        Example:
            >>> rag = ProjectRAG("data/projects/test", "sk-...")
            >>> # Index not created yet, will be created on first search/ingest
        """
        self.project_dir = project_dir
        self.index_dir = os.path.join(project_dir, "rag_faiss")
        self.openai_api_key = openai_api_key
        self._embeddings = None  # Lazy-loaded
        logger.info(f"Initializing ProjectRAG for: {project_dir}")
        logger.debug(f"FAISS index directory: {self.index_dir}")
        
    @property
    def embeddings(self):
        """Lazy-load embeddings with runtime config validation."""
        if self._embeddings is None:
            try:
                # Use separate embedding model from config (runtime resolution)
                from app.config import settings
                self._embeddings = OpenAIEmbeddings(
                    api_key=self.openai_api_key,
                    model=settings.embedding_model
                )
                logger.debug(f"OpenAI embeddings initialized (model={settings.embedding_model})")
            except Exception as e:
                logger.error(f"Failed to initialize embeddings: {e}", exc_info=True)
                raise
        return self._embeddings

    def _load_or_create(self) -> FAISS:
        """
        Load an existing FAISS index from disk or create a new empty one.
        
        This is a private helper method that implements lazy loading of the vector store.
        It first checks if the index directory exists. If it does, it attempts to load
        the existing FAISS index. If loading fails (corrupted index, version mismatch),
        it falls back to creating a new empty index.
        
        If no index exists, it creates a new FAISS index with a single placeholder
        document containing "(empty)". This placeholder ensures the index is valid
        and can be searched (though it will return no meaningful results until documents
        are ingested).
        
        The method uses allow_dangerous_deserialization=True because FAISS indices
        can contain arbitrary Python objects. In a production environment, you might
        want to add additional validation.
        
        Returns:
            FAISS: A FAISS vector store instance ready for search/ingestion operations.
                  The index is either loaded from disk or freshly created.
        
        Raises:
            Exception: If FAISS index creation fails (embedding API error, disk full, etc.)
        
        Side Effects:
            - May create the index directory on disk
            - May create/load FAISS index files
            - Logs the operation
        
        Note:
            This method is called internally by ingest_texts() and search().
            You typically don't call it directly.
        
        Example:
            >>> # Internal use only
            >>> vs = rag._load_or_create()
            >>> # vs is now a FAISS instance, either loaded or newly created
        """
        if os.path.exists(self.index_dir):
            logger.debug(f"Loading existing FAISS index from: {self.index_dir}")
            try:
                vs = FAISS.load_local(self.index_dir, self.embeddings, allow_dangerous_deserialization=True)
                logger.debug("FAISS index loaded successfully")
                return vs
            except Exception as e:
                logger.warning(f"Failed to load existing index, creating new one: {e}")
        
        # Create empty index if none exists
        logger.info("Creating new empty FAISS index")
        try:
            vs = FAISS.from_texts(["(empty)"], self.embeddings)
            logger.debug("Empty FAISS index created")
            return vs
        except Exception as e:
            logger.error(f"Failed to create FAISS index: {e}", exc_info=True)
            raise

    import hashlib
    # Try alternate import for text splitter (LangChain 0.2+ split)
    try:
        from langchain.text_splitter import RecursiveCharacterTextSplitter
    except ImportError:
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        
    from app.config import settings

    def ingest_texts(self, texts: List[str], source: str = "manual") -> int:
        """
        Add text documents to the project's knowledge base (RAG index).
        """
        logger.debug(f"Ingesting texts from source '{source}'")
        
        try:
            vs = self._load_or_create()
            
            # Setup splitter with configured settings
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=settings.rag_chunk_size,
                chunk_overlap=settings.rag_chunk_overlap
            )
            
            new_docs = []
            
            # Process each raw text
            for text in texts:
                # Split text into chunks
                chunks = splitter.split_text(text)
                
                for chunk in chunks:
                    # Generate hash for deduplication
                    # Hash is based on content + source to allow same content from different sources
                    content_hash = hashlib.md5((chunk + source).encode()).hexdigest()
                    
                    # Create document
                    doc = Document(
                        page_content=chunk, 
                        metadata={
                            "source": source,
                            "hash": content_hash
                        }
                    )
                    
                    new_docs.append(doc)

            if not new_docs:
                logger.warning("No documents created after splitting (empty input?)")
                return 0
                
            vs.add_documents(new_docs)
            logger.debug(f"Added {len(new_docs)} chunks to vector store")
            
            vs.save_local(self.index_dir)
            logger.info(f"Saved FAISS index to: {self.index_dir}")
            
            return len(new_docs)
        except Exception as e:
            logger.error(f"Failed to ingest texts: {e}", exc_info=True)
            raise

    def search(self, query: str, k: int = 4) -> List[Document]:
        """
        Search the project's knowledge base using semantic similarity.
        Deduplicates results based on content hash.
        """
        logger.debug(f"Searching RAG index with query: '{query[:50]}...' (k={k})")
        
        try:
            vs = self._load_or_create()
            
            # Request 2x k to allow for deduplication filtering
            fetch_k = k * 2
            results = vs.similarity_search(query, k=fetch_k)
            
            # Filter out the "(empty)" placeholder if it's the only result
            if len(results) == 1 and results[0].page_content == "(empty)":
                logger.debug("Only empty placeholder found, returning no results")
                return []
            
            # Deduplicate results based on hash
            seen_hashes = set()
            unique_results = []
            
            for doc in results:
                # If hash not present (legacy docs), generate it on fly or skip dedup check
                doc_hash = doc.metadata.get("hash")
                if not doc_hash:
                    # Fallback to hashing content if no metadata hash
                    doc_hash = hashlib.md5((doc.page_content + doc.metadata.get("source", "")).encode()).hexdigest()
                
                if doc_hash not in seen_hashes:
                    seen_hashes.add(doc_hash)
                    unique_results.append(doc)
                    if len(unique_results) >= k:
                        break
            
            logger.debug(f"Found {len(unique_results)} relevant documents (deduped from {len(results)})")
            return unique_results
        except Exception as e:
            logger.error(f"Failed to search RAG index: {e}", exc_info=True)
            raise

