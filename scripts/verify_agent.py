"""
Verification Script for Social Media Agent
Tests the end-to-end workflow by stimulating the graph with a sequence of user requests.
"""
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.graph import build_graph
from memory.core import MemoryStore
from memory.preferences import PreferencesManager
from app.rag import ProjectRAG
from app.config import settings
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage
import uuid

def run_verification():
    print("Starting Social Media Agent Verification...")
    
    # Setup
    project_dir = os.path.join(settings.data_dir, "test_project")
    if not os.path.exists(project_dir):
        os.makedirs(project_dir)
        
    print(f"Project directory: {project_dir}")
    
    # Mocks / Real Objects
    # We need a real DB connection for MemoryStore
    from app.db import get_project_db
    conn = get_project_db(project_dir).connect()
    store = MemoryStore(conn)
    prefs = PreferencesManager(project_dir)
    rag = ProjectRAG(project_dir, settings.openai_api_key)
    
    # Initialize LLM
    llm = ChatOpenAI(
        api_key=settings.openai_api_key,
        model=settings.model,
        temperature=0
    )
    
    # Build Graph
    print("Building graph...")
    graph = build_graph(llm, store, rag, prefs, 10, 5000)
    
    conversation_id = str(uuid.uuid4())
    print(f"Conversation ID: {conversation_id}")
    
    # Test Case 1: Create Content
    print("\n\n--- Test Case 1: Create Content ---")
    query = "Create a Twitter post about the future of AI Agents."
    state = {
        "conversation_id": conversation_id,
        "user_input": query,
        "retrieved": "",
        "summary": "",
        "recent": [],
        "answer": ""
    }
    result = graph.invoke(state)
    print(f"User: {query}")
    print(f"Agent: {result['answer']}")
    
    # Update history for next turn (simulate what the app does)
    store.add_message(conversation_id, "user", query)
    store.add_message(conversation_id, "assistant", result['answer'])
    
    # Test Case 2: Content + Image
    print("\n\n--- Test Case 2: Generate Image ---")
    query = "That's good. Now generate an image for it showing a robot typing on a laptop."
    state["user_input"] = query
    # Need to refresh memory/recent
    state["recent"] = store.get_recent(conversation_id, 10)
    
    result = graph.invoke(state)
    print(f"User: {query}")
    print(f"Agent: {result['answer']}")
    
    store.add_message(conversation_id, "user", query)
    store.add_message(conversation_id, "assistant", result['answer'])

    # Test Case 3: Schedule
    print("\n\n--- Test Case 3: Schedule Post ---")
    query = "Schedule this post for tomorrow at 10 AM."
    state["user_input"] = query
    state["recent"] = store.get_recent(conversation_id, 10)
    
    result = graph.invoke(state)
    print(f"User: {query}")
    print(f"Agent: {result['answer']}")
    
    print("\n\nVerification Complete.")
    
if __name__ == "__main__":
    run_verification()
