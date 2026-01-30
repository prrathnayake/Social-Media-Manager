import pytest
import shutil
import tempfile
import os
import sys
from unittest.mock import MagicMock, patch, AsyncMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from langchain_core.messages import AIMessage, ToolMessage, HumanMessage
from app.graph import build_graph
from memory.core import MemoryStore
from app.rag import ProjectRAG
from app.llms import LLMs

@pytest.mark.asyncio
class TestGraphIntegration:
    @pytest.fixture(autouse=True)
    def setup(self):
        self.test_dir = tempfile.mkdtemp()
        self.project_dir = os.path.join(self.test_dir, "test_project")
        os.makedirs(self.project_dir)
        self.db_path = os.path.join(self.project_dir, "project.sqlite3")
        self.store = MemoryStore(self.db_path)
        
        self.rag = MagicMock(spec=ProjectRAG)
        self.rag.search.return_value = []
        
        self.prefs = MagicMock()
        # Configure return values (AIMessage) so they are not mocks/coroutines
        utility_response = AIMessage(content='{"next_node": "build_prompt", "execution_mode": "EXECUTE", "approval_required": false}')
        chat_response = AIMessage(content="Generated content.")

        self.mock_chat = MagicMock()
        self.mock_chat.invoke = AsyncMock(return_value=chat_response) 
        self.mock_chat.ainvoke = AsyncMock(return_value=chat_response)
        self.mock_chat.llm = MagicMock() 
        self.mock_chat.llm.ainvoke = AsyncMock(return_value=chat_response)
        self.mock_chat.llm.invoke = AsyncMock(return_value=chat_response)

        self.mock_utility = MagicMock()
        self.mock_utility.ainvoke = AsyncMock(return_value=utility_response) 
        self.mock_utility.invoke = AsyncMock(return_value=utility_response)
        self.mock_utility.llm = MagicMock() 
        self.mock_utility.llm.ainvoke = AsyncMock(return_value=utility_response)
        self.mock_utility.llm.invoke = AsyncMock(return_value=utility_response)
        
        self.llms = LLMs(t0=self.mock_utility, t1=self.mock_chat, t2=self.mock_chat)
        
        # Patch ScopeGuardian
        self.scope_patcher = patch('app.scope.ScopeGuardian')
        self.mock_scope_cls = self.scope_patcher.start()
        self.mock_scope = self.mock_scope_cls.return_value
        self.mock_scope.classify = AsyncMock(return_value={"scope": "SOCIAL_MEDIA_RELATED"})
        
        # Patch UsageGuard
        self.usage_patcher = patch('app.usage.UsageGuard')
        self.mock_usage = self.usage_patcher.start()
        self.mock_usage.return_value.check_limit.return_value = True

        yield
        
        self.scope_patcher.stop()
        self.usage_patcher.stop()
        try: shutil.rmtree(self.test_dir)
        except OSError: pass

    async def test_deep_thinking_execution(self):
        """Test full flow: Scope -> Context -> Plan -> Generate"""
        
        # Patching these where they are IMPORTED in app.graph
        # When app.graph does `_context_verifier = ContextVerifier(llms)`, it calls the class.
        # So we patch the class in app.graph namespace.
        with patch('app.graph.ContextVerifier') as MockVerifier, \
             patch('app.graph.ContextReporter') as MockReporter, \
             patch('app.graph.TaskClassifier') as MockClassifier, \
             patch('app.graph.PlanDrafter') as MockDrafter, \
             patch('app.graph.PlanCritic') as MockCritic, \
             patch('app.graph.PlanFinalizer') as MockFinalizer, \
             patch('app.llm_controller.run_llm', new_callable=AsyncMock) as MockRunLLM:
             
            # 1. Context Verifier
            mock_verifier_instance = MagicMock()
            mock_verifier_instance.run = AsyncMock(return_value={
                "status": "READY", 
                "execution_mode": "REPORTING",
                "tool_calls": [], 
                "missing_info": []
            })
            MockVerifier.return_value = mock_verifier_instance
            
            # 2. Context Reporter
            mock_reporter_instance = MagicMock()
            mock_reporter_instance.run = AsyncMock(return_value="Context Report Content")
            MockReporter.return_value = mock_reporter_instance
            
            # 3. Task Classifier
            mock_classifier_instance = MagicMock()
            mock_classifier_instance.run = AsyncMock(return_value={
                "domain": "CONTENT", 
                "job_type": "POST",
                "details": {}
            })
            MockClassifier.return_value = mock_classifier_instance
            
            # 4. Plan Drafter
            mock_drafter_instance = MagicMock()
            mock_drafter_instance.run = AsyncMock(return_value={
                "title": "Draft Plan", 
                "steps": ["Step 1"]
            })
            MockDrafter.return_value = mock_drafter_instance
            
            # 5. Plan Critic
            mock_critic_instance = MagicMock()
            mock_critic_instance.run = AsyncMock(return_value={
                "status": "APPROVED",
                "feedback": "Looks good",
                "execution_mode": "EXECUTE"
            })
            MockCritic.return_value = mock_critic_instance
            
            # 6. Plan Finalizer
            mock_finalizer_instance = MagicMock()
            mock_finalizer_instance.run = AsyncMock(return_value="Final Instructions")
            MockFinalizer.return_value = mock_finalizer_instance
            
            # 7. Generate Node (via run_llm)
            # This is the final step where LLM generates content
            MockRunLLM.return_value = (AIMessage(content="Generated Post Content"), {})
            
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
                "conversation_id": "test_deep_1",
                "user_input": "Create a post about AI",
                "messages": [],
            }
            
            result = await graph.ainvoke(state, config={"recursion_limit": 100})
            
            assert result["answer"] == "Generated Post Content"
            assert result["context_report"] == "Context Report Content"
            assert result["draft_prompts"]["main"] == "Final Instructions"
