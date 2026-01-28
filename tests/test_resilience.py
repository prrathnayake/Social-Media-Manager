import pytest
from unittest.mock import MagicMock, call
import httpx
from app.utils.resilience import ResilientEmbeddings, TRANSIENT_ERRORS

class MockBaseEmbeddings:
    def __init__(self):
        self.call_count = 0
    
    def embed_documents(self, texts):
        self.call_count += 1
        # Simulate transient failure 2 times
        if self.call_count <= 2:
            raise httpx.NetworkError("Transient Net Error")
        return [[0.1, 0.2] for _ in texts]

    def embed_query(self, text):
         self.call_count += 1
         if self.call_count <= 2:
              raise httpx.TimeoutException("Timeout")
         return [0.1, 0.2]

def test_resilient_embeddings_documents_retry():
    base = MockBaseEmbeddings()
    resilient = ResilientEmbeddings(base)
    
    # Should succeed after 2 failures (3rd attempt)
    result = resilient.embed_documents(["test"])
    
    assert base.call_count == 3
    assert len(result) == 1
    assert result[0] == [0.1, 0.2]

def test_resilient_embeddings_query_retry():
    base = MockBaseEmbeddings()
    resilient = ResilientEmbeddings(base)
    
    # Should succeed after 2 failures
    result = resilient.embed_query("test")
    
    assert base.call_count == 3
    assert result == [0.1, 0.2]

def test_resilient_max_retries_exceeded():
    base = MagicMock()
    # Always fail
    base.embed_documents.side_effect = httpx.NetworkError("Fatal")
    
    resilient = ResilientEmbeddings(base)
    
    from tenacity import RetryError
    
    # Should raise underlying error after max retries (3)
    with pytest.raises(httpx.NetworkError):
        resilient.embed_documents(["test"])
        
    # Standard policy is 3 attempts
    assert base.embed_documents.call_count >= 3
