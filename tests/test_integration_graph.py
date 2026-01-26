import pytest
import shutil
import tempfile
import os
import sys
from unittest.mock import MagicMock, patch, AsyncMock

# Fix sys.path to include project root environment for imports to work correctly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from langchain_core.messages import AIMessage, ToolMessage
from app.graph import build_graph
from memory.core import MemoryStore
from app.rag import ProjectRAG
from app.llms import LLMs

@pytest.mark.asyncio
class TestGraphIntegration:
    @pytest.fixture(autouse=True)
    def setup(self):
        # Create a temporary directory
        self.test_dir = tempfile.mkdtemp()
        self.project_dir = os.path.join(self.test_dir, "test_project")
        os.makedirs(self.project_dir)
        
        # Setup DB
        self.db_path = os.path.join(self.project_dir, "project.sqlite3")
        self.store = MemoryStore(self.db_path)
        
        # Setup Mock RAG
        self.rag = MagicMock(spec=ProjectRAG)
        self.rag.search.return_value = []
        
        # Setup Mock Prefs
        self.prefs = MagicMock()
        self.prefs.load_preferences.return_value = {}
        
        # Create BASE mocks (the inner ChatOpenAI) - Configure in tests
        self.mock_chat_base = MagicMock()
        self.mock_utility_base = MagicMock()
        
        # Create WRAPPER mocks (GuardedChatOpenAI) that hold the base
        self.mock_chat = MagicMock()
        self.mock_chat.llm = self.mock_chat_base
        
        self.mock_utility = MagicMock()
        self.mock_utility.llm = self.mock_utility_base
        
        # Map chat->t1, utility->t0. T2->chat (mock)
        self.llms = LLMs(t0=self.mock_utility, t1=self.mock_chat, t2=self.mock_chat)
        
        # Patch ScopeGuardian to always allow
        self.scope_patcher = patch('app.scope.ScopeGuardian')
        self.mock_scope_cls = self.scope_patcher.start()
        self.mock_scope_instance = self.mock_scope_cls.return_value
        self.mock_scope_instance.classify = AsyncMock()
        self.mock_scope_instance.classify.return_value = {"scope": "SOCIAL_MEDIA_RELATED"}
        
        # Patch UsageGuard
        self.usage_patcher = patch('app.usage.UsageGuard')
        self.mock_usage = self.usage_patcher.start()
        self.mock_usage_instance = self.mock_usage.return_value
        self.mock_usage_instance.check_limit.return_value = True
        
        yield
        
        self.scope_patcher.stop()
        self.usage_patcher.stop()
        try:
            shutil.rmtree(self.test_dir)
        except OSError: pass

    async def test_simple_turn_execution(self):
        """Test a simple user query -> answer flow without tools."""
        
        # Patch the namespace where build_graph will lookup these classes
        with patch('app.graph.ControlDecision') as MockController, \
             patch('app.graph.IntentClarifier') as MockClarifier:
            
            # Setup Controller Mock to route to execution
            mock_controller_instance = MockController.return_value
            mock_controller_instance.run = AsyncMock(return_value={
                "next_node": "build_prompt", 
                "execution_mode": "EXECUTE",
                "approval_required": False,
                "awaiting_user": False
            })
            
            # Setup IntentClarifier Mock
            mock_clarifier_instance = MockClarifier.return_value
            mock_clarifier_instance.run = AsyncMock(return_value={
                "needs_clarification": False,
                "user_act": "NEW_TASK"
            })
            
            # 1. Mock Utility (T0) - used by IntentClarifier/Routing
            async def utility_response(*args, **kwargs):
                return AIMessage(content='{"intent": "CHAT_ONLY", "needs_clarification": false}')
            self.mock_utility_base.ainvoke.side_effect = utility_response
            self.mock_utility_base.bind_tools.return_value.ainvoke.side_effect = utility_response

            # 2. Mock Chat (T1) - used by Generate
            async def hello_response(*args, **kwargs):
                return AIMessage(content="Hello world")
            self.mock_chat_base.ainvoke.side_effect = hello_response
            self.mock_chat_base.bind_tools.return_value.ainvoke.side_effect = hello_response
            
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
            
            # Invoke (Async)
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
                "execution_mode": "EXECUTE",
                "answer": ""
            }
            
            result = await graph.ainvoke(state)
            
            # Assertions
            assert result["answer"] == "Hello world"
            
            # Verify persistence
            msgs = self.store.get_recent("test_convo_1", limit=10)
            assert len(msgs) == 2
            assert msgs[0][0] == "user"
            assert msgs[0][1] == "Hi there"
            assert msgs[1][0] == "assistant"
            assert msgs[1][1] == "Hello world"

    async def test_tool_loop_execution(self):
        """Test a flow where the LLM calls a tool (calc) and then answers."""
        
        with patch('app.graph.ControlDecision') as MockController:
            # Setup Controller Mock to route to execution
            mock_controller_instance = MockController.return_value
            mock_controller_instance.run = AsyncMock(return_value={
                "next_node": "build_prompt", 
                "execution_mode": "EXECUTE",
                "approval_required": False,
                "awaiting_user": False
            })
            
            # Mock LLM behavior for loop
            tool_call_msg = AIMessage(
                content="",
                tool_calls=[{"name": "calc", "args": {"expression": "2 + 2"}, "id": "call_123"}]
            )
            final_answer_msg = AIMessage(content="The result is 4")
            
            # Side effect on ainvoke
            async def llm_side_effect(messages, **kwargs):
                last = messages[-1] if messages else None
                if last and isinstance(last, ToolMessage):
                    return final_answer_msg
                return tool_call_msg
                
            self.mock_chat_base.ainvoke.side_effect = llm_side_effect
            self.mock_chat_base.bind_tools.return_value.ainvoke.side_effect = llm_side_effect
            
            # Configure Utility too just in case
            async def util_response(*args, **kwargs):
                return AIMessage(content="OK")
            self.mock_utility_base.ainvoke.side_effect = util_response
            self.mock_utility_base.bind_tools.return_value.ainvoke.side_effect = util_response
            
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
                "execution_mode": "EXECUTE",
                "messages": []
            }
            
            result = await graph.ainvoke(state)
            
            # Assertions
            assert result["answer"] == "The result is 4"
            
            has_tool_msg = any(isinstance(m, ToolMessage) for m in result["messages"])
            assert has_tool_msg is True
            
            msgs = self.store.get_recent("test_convo_2", limit=10)
            assert msgs[-1][1] == "The result is 4"
