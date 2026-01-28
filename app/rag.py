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
                from app.utils.resilience import ResilientEmbeddings
                
                base_embeddings = OpenAIEmbeddings(
                    api_key=self.openai_api_key,
                    model=settings.embedding_model
                )
                self._embeddings = ResilientEmbeddings(base_embeddings)
                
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
        if os.path.exists(self.index_dir) and os.path.exists(os.path.join(self.index_dir, "index.faiss")):
            logger.debug(f"Loading existing FAISS index from: {self.index_dir}")
            try:
                vs = FAISS.load_local(self.index_dir, self.embeddings, allow_dangerous_deserialization=True)
                logger.debug("FAISS index loaded successfully")
                return vs
            except Exception as e:
                logger.warning(f"Failed to load existing index (recreating): {e}")
        
        # Create empty index if none exists or load failed
        logger.info(f"Creating new empty FAISS index (Path: {self.index_dir})")
        try:
            vs = FAISS.from_texts(["(empty)"], self.embeddings)
            # OPTIONAL: Initialize dir but don't save empty index yet to avoid clutter?
            # Or save it to prevent "creating new" log on every reboot?
            # Let's NOT save empty index to disk automatically, wait for ingestion.
            return vs
        except Exception as e:
            logger.error(f"Failed to create FAISS index: {e}", exc_info=True)
            raise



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


class GlobalRAG(ProjectRAG):
    """
    Global RAG system for the 'knowledge/' directory at project root.
    Shared across all projects.
    """
    def __init__(self, openai_api_key: str):
        from app.config import settings
        
        self.knowledge_dir = settings.knowledge_dir
        # Determine index dir relative to knowledge dir or standard location
        # Keeping index separate from content is cleaner.
        # If knowledge is "knowledge", index is "data/rag_faiss_global" ?
        # Or just "rag_faiss_global" at root?
        # Let's keep it at root for now to match legacy, but derived from logic if possible?
        # Actually, let's just use a fixed root path for the INDEX to avoid polluting the user's content folder.
        
        root_dir = os.path.dirname(os.path.dirname(__file__))
        self.index_dir = os.path.join(root_dir, "rag_faiss_global")
        
        self.openai_api_key = openai_api_key
        self._embeddings = None
        
        # Ensure knowledge dir exists
        if not os.path.exists(self.knowledge_dir):
            os.makedirs(self.knowledge_dir, exist_ok=True)
            
        logger.info(f"Initializing GlobalRAG for: {self.knowledge_dir}")
        
    def ingest_knowledge_files(self) -> int:
        """Scan knowledge/ folder and ingest new/modified files."""
        import json
        
        supported_exts = {".txt", ".md", ".pdf"}
        total_chunks = 0
        
        # Load manifest
        manifest_path = os.path.join(self.index_dir, "manifest.json")
        manifest = {}
        if os.path.exists(manifest_path):
            try:
                with open(manifest_path, "r") as f:
                    manifest = json.load(f)
            except Exception:
                logger.warning("Failed to load global knowledge manifest, starting fresh.")
        
        new_manifest = manifest.copy()
        
        # Walk directory
        for root, dirs, files in os.walk(self.knowledge_dir):
             # Determine category from folder name
             # If root is 'knowledge/', category is 'general'
             # If 'knowledge/foo', category is 'foo'
             rel_path = os.path.relpath(root, self.knowledge_dir)
             category = "general" if rel_path == "." else rel_path.replace(os.sep, "_")
             
             for file in files:
                ext = os.path.splitext(file)[1].lower()
                if ext not in supported_exts:
                    continue
                    
                path = os.path.join(root, file)
                try:
                    mtime = os.path.getmtime(path)
                    
                    # Size Limit Check (10MB)
                    if os.path.getsize(path) > 10 * 1024 * 1024:
                        logger.warning(f"Skipping large file {file} ({os.path.getsize(path)//1024//1024}MB > 10MB)")
                        continue

                    file_id = f"global:{category}:{file}"
                    
                    # Skip if already ingested and not modified
                    if file_id in manifest and manifest[file_id] == mtime:
                        continue
                        
                    content = ""
                    if ext == ".pdf":
                        from pypdf import PdfReader
                        reader = PdfReader(path)
                        content = "\n".join([page.extract_text() for page in reader.pages if page.extract_text()])
                    else:
                        with open(path, "rb") as f:
                            raw = f.read()
                        try:
                            content = raw.decode("utf-8")
                        except UnicodeDecodeError:
                            content = raw.decode("latin-1", errors="ignore")
                            
                    if content:
                        # Ingest with Category Metadata
                        n = self.ingest_texts([content], source=file_id, category=category)
                        total_chunks += n
                        new_manifest[file_id] = mtime
                        logger.info(f"Ingested global file: {file} (Category: {category})")
                except Exception as e:
                    logger.error(f"Failed to ingest global file {file}: {e}")
        
        # Save manifest
        if total_chunks > 0:
            os.makedirs(self.index_dir, exist_ok=True)
            with open(manifest_path, "w") as f:
                json.dump(new_manifest, f)
                    
        return total_chunks

    def ingest_texts(self, texts: List[str], source: str = "manual", category: str = "general") -> int:
        """Override to inject category metadata."""
        logger.debug(f"Ingesting texts '{source}' [Category: {category}]")
        
        try:
            vs = self._load_or_create()
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=settings.rag_chunk_size,
                chunk_overlap=settings.rag_chunk_overlap
            )
            
            new_docs = []
            for text in texts:
                chunks = splitter.split_text(text)
                for chunk in chunks:
                    content_hash = hashlib.md5((chunk + source).encode()).hexdigest()
                    doc = Document(
                        page_content=chunk, 
                        metadata={
                            "source": source,
                            "hash": content_hash,
                            "category": category  # Added Metadata
                        }
                    )
                    new_docs.append(doc)

            if not new_docs: return 0
                
            vs.add_documents(new_docs)
            vs.save_local(self.index_dir)
            return len(new_docs)
        except Exception as e:
            logger.error(f"Failed to ingest texts: {e}", exc_info=True)
            raise

    def search(self, query: str, k: int = 4, categories: List[str] = None) -> List[Document]:
        """Search with optional category filtering."""
        logger.debug(f"Searching Global RAG: '{query[:30]}...' (Cats: {categories})")
        
        try:
            vs = self._load_or_create()
            
            # Use metadata filtering if categories provided
            filter_dict = None
            if categories:
                 # FAISS filter syntax depends on wrapper, usually it's strict eq. 
                 # LangChain FAISS supports 'filter' arg as dict {field: value} or list.
                 # Complex OR filtering might need custom fetch. 
                 # For now, let's fetch more and filter in Python for reliability with basic FAISS.
                 pass

            fetch_k = k * 4 if categories else k * 2
            results = vs.similarity_search(query, k=fetch_k)
            
            filtered = []
            seen_hashes = set()
            
            for doc in results:
                 if doc.page_content == "(empty)": continue
                 
                 # Category Filter
                 if categories:
                      doc_cat = doc.metadata.get("category", "general")
                      if doc_cat not in categories:
                           continue
                 
                 # Dedup
                 doc_hash = doc.metadata.get("hash") or hashlib.md5(doc.page_content.encode()).hexdigest()
                 if doc_hash not in seen_hashes:
                      seen_hashes.add(doc_hash)
                      filtered.append(doc)
                      if len(filtered) >= k: break
            
            return filtered
        except Exception as e:
            logger.error(f"Failed to search Global RAG: {e}", exc_info=True)
            raise
