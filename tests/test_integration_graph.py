
import unittest
import shutil
import tempfile
import os
import json
import sys
from unittest.mock import MagicMock, patch

# Fix sys.path to include project root environment for imports to work correctly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool

from app.graph import build_graph, State
from app.db import get_project_db
from memory.core import MemoryStore
from app.rag import ProjectRAG
from app.llms import LLMs
from app.processors import ControlDecision

class TestGraphIntegration(unittest.TestCase):
    def setUp(self):
        # Create a temporary directory
        self.test_dir = tempfile.mkdtemp()
        self.project_dir = os.path.join(self.test_dir, "test_project")
        os.makedirs(self.project_dir)
        
        # Setup DB
        # Setup DB (MemoryStore manages connections now)
        self.db_path = os.path.join(self.project_dir, "project.sqlite3")
        self.store = MemoryStore(self.db_path)
        
        # Setup Mock RAG
        self.rag = MagicMock(spec=ProjectRAG)
        self.rag.search.return_value = []
        
        # Setup Mock Prefs
        self.prefs = MagicMock()
        self.prefs.load_preferences.return_value = {}
        
        # Setup Mock LLMs
        self.mock_chat = MagicMock()
        self.mock_utility = MagicMock()
        # Map chat->t1, utility->t0. T2->chat (mock)
        self.llms = LLMs(t0=self.mock_utility, t1=self.mock_chat, t2=self.mock_chat)
        
        # Patch ScopeGuardian to always allow
        self.scope_patcher = patch('app.scope.ScopeGuardian')
        self.mock_scope_cls = self.scope_patcher.start()
        self.mock_scope_instance = self.mock_scope_cls.return_value
        self.mock_scope_instance.classify.return_value = {"scope": "SOCIAL_MEDIA_RELATED"}
        
        # Patch UsageGuard
        self.usage_patcher = patch('app.usage.UsageGuard')
        self.mock_usage = self.usage_patcher.start()
        self.mock_usage_instance = self.mock_usage.return_value
        self.mock_usage_instance.check_limit.return_value = True
        
    def tearDown(self):
        self.scope_patcher.stop()
        self.usage_patcher.stop()
        try:
            shutil.rmtree(self.test_dir)
        except OSError: pass

    @patch('app.processors.ControlDecision')
    def test_simple_turn_execution(self, MockController):
        """Test a simple user query -> answer flow without tools."""
        
        # Setup Controller Mock to route to execution
        mock_controller_instance = MockController.return_value
        mock_controller_instance.run.return_value = {
            "next_node": "build_prompt", 
            "execution_mode": "EXECUTE",
            "approval_required": False
        }
        
        # Mock LLM response
        self.mock_chat.bind_tools.return_value.invoke.return_value = AIMessage(content="Hello world")
        
        # Build Graph
        graph = build_graph(
            self.llms, 
            self.store, 
            self.rag, 
            self.prefs, 
            recent_turns=5, 
            summary_trigger_chars=1000, 
            project_dir=self.project_dir
        )
        
        # Invoke
        state = {
            "conversation_id": "test_convo_1",
            "user_input": "Hi there",
            "messages": [],
            "retrieved_docs": "", 
            "organic_memories": "",
            "pinned_memories": "",
            "summary": "",
            "preferences": "",
            "recent": [],
            "image_brief": {},
            "prompt_state": "GATHERING",
            "answer": ""
        }
        
        result = graph.invoke(state)
        
        # Assertions
        self.assertEqual(result["answer"], "Hello world")
        
        # Verify persistence
        msgs = self.store.get_recent("test_convo_1", limit=10)
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0][0], "user")
        self.assertEqual(msgs[0][1], "Hi there")
        self.assertEqual(msgs[1][0], "assistant")
        self.assertEqual(msgs[1][1], "Hello world")

    @patch('app.processors.ControlDecision')
    def test_tool_loop_execution(self, MockController):
        """Test a flow where the LLM calls a tool (calc) and then answers."""
        
        # Setup Controller Mock to route to execution
        mock_controller_instance = MockController.return_value
        mock_controller_instance.run.return_value = {
            "next_node": "build_prompt", 
            "execution_mode": "EXECUTE",
            "approval_required": False
        }
        
        # Mock LLM behavior for loop
        # 1st call: Returns tool call
        # 2nd call: Returns final answer
        
        tool_call_msg = AIMessage(
            content="",
            tool_calls=[{"name": "calc", "args": {"expression": "2 + 2"}, "id": "call_123"}]
        )
        final_answer_msg = AIMessage(content="The result is 4")
        
        # We need to simulate the bind_tools.invoke behavior
        # The graph calls llm_with_tools.invoke(messages)
        # We need a side_effect that checks the input messages length or content to decide what to return
        
        def llm_side_effect(messages):
            # If last message is tool output, return final answer
            last = messages[-1]
            if isinstance(last, ToolMessage):
                return final_answer_msg
            # If last message is from build_prompt (list of Human/System), return tool call
            return tool_call_msg
            
        self.mock_chat.bind_tools.return_value.invoke.side_effect = llm_side_effect
        
        # Build Graph
        graph = build_graph(
            self.llms, 
            self.store, 
            self.rag, 
            self.prefs, 
            recent_turns=5, 
            summary_trigger_chars=1000, 
            project_dir=self.project_dir
        )
        
        state = {
            "conversation_id": "test_convo_2",
            "user_input": "Calculate 2+2",
            "messages": []
        }
        
        result = graph.invoke(state)
        
        # Assertions
        self.assertEqual(result["answer"], "The result is 4")
        
        # Check that tool execution actually happened
        # We can inspect the messages in the state to see if a ToolMessage exists
        # Note: 'messages' in result might accumulate if using add_messages, let's check
        
        has_tool_msg = any(isinstance(m, ToolMessage) for m in result["messages"])
        self.assertTrue(has_tool_msg, "ToolMessage should be present in state messages")
        
        # Verify persistence
        msgs = self.store.get_recent("test_convo_2", limit=10)
        # Expecting: User, Assistant (answer)
        # Tool messages are NOT currently persisted in get_recent (it selects role, content from DB)
        # DB stores everything. get_recent filters?
        # get_recent: SELECT role, content FROM messages ...
        # If tool messages were saved, they should appear.
        # But let's check the LAST message content
        self.assertEqual(msgs[-1][1], "The result is 4")

if __name__ == "__main__":
    unittest.main()
