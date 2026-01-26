"""
Final verification tests for gateway-level tool safety.
Ensures run_llm correctly filters tools based on intent and tier.
"""
import unittest
import asyncio
from unittest.mock import MagicMock, patch
from app.llm_controller import run_llm
from langchain_core.messages import AIMessage

class TestToolGateway(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.mock_llm = MagicMock()
        self.mock_llm_instance = MagicMock()
        self.mock_llm.llm = self.mock_llm_instance
        # Mock ainvoke to return an awaitable AIMessage
        future = asyncio.Future()
        future.set_result(AIMessage(content="Mock response"))
        self.mock_llm_instance.ainvoke.return_value = future
        self.mock_llm_instance.bind_tools.return_value = self.mock_llm_instance

    @patch("app.llm_controller.settings")
    @patch("app.llm_controller.select_model")
    @patch("app.llm_controller.builder")
    async def test_image_generation_intent_tools(self, mock_builder, mock_select_model, mock_settings):
        """Verify only image-related tools are bound for IMAGE_GENERATION intent."""
        mock_settings.llm_mock_mode = False
        mock_settings.log_llm_payloads = False
        mock_select_model.return_value = self.mock_llm
        mock_builder.registry.get.return_value = MagicMock(required_vars=[], blocks=[])
        mock_builder.build.return_value = {"final_prompt": "test", "meta": {}}
        
        state = {"confirmed_intent": "IMAGE_GENERATION"}
        # Use simple objects with name attribute
        calc = MagicMock(); calc.name = "calc"
        gen = MagicMock(); gen.name = "generate_media_asset"
        sched = MagicMock(); sched.name = "schedule_post"
        
        tools = [calc, gen, sched]
        
        await run_llm(
            call_id="agent.system",
            variables={},
            state=state,
            tools=tools,
            llms=MagicMock()
        )
        
        self.mock_llm_instance.bind_tools.assert_called_once()
        bound_tools = self.mock_llm_instance.bind_tools.call_args[0][0]
        bound_names = [t.name for t in bound_tools]
        
        self.assertIn("generate_media_asset", bound_names)
        self.assertIn("calc", bound_names) # SAFE_TOOLS
        self.assertNotIn("schedule_post", bound_names)

    @patch("app.llm_controller.settings")
    @patch("app.llm_controller.select_model")
    @patch("app.llm_controller.builder")
    async def test_chat_only_intent_tools(self, mock_builder, mock_select_model, mock_settings):
        """Verify restricted tools for CHAT_ONLY intent."""
        mock_settings.llm_mock_mode = False
        mock_settings.log_llm_payloads = False
        mock_select_model.return_value = self.mock_llm
        mock_builder.registry.get.return_value = MagicMock(required_vars=[], blocks=[])
        mock_builder.build.return_value = {"final_prompt": "test", "meta": {}}
        
        state = {"confirmed_intent": "CHAT_ONLY"}
        calc = MagicMock(); calc.name = "calc"
        gen = MagicMock(); gen.name = "generate_media_asset"
        
        tools = [calc, gen]
        
        await run_llm(
            call_id="agent.system",
            variables={},
            state=state,
            tools=tools,
            llms=MagicMock()
        )
        
        bound_tools = self.mock_llm_instance.bind_tools.call_args[0][0]
        bound_names = [t.name for t in bound_tools]
        
        self.assertIn("calc", bound_names)
        self.assertNotIn("generate_media_asset", bound_names)

    @patch("app.llm_controller.settings")
    @patch("app.llm_controller.select_model")
    @patch("app.llm_controller.builder")
    async def test_unknown_intent_safe_tools(self, mock_builder, mock_select_model, mock_settings):
        """Verify fallback to safe tools when intent is unknown."""
        mock_settings.llm_mock_mode = False
        mock_settings.log_llm_payloads = False
        mock_select_model.return_value = self.mock_llm
        mock_builder.registry.get.return_value = MagicMock(required_vars=[], blocks=[])
        mock_builder.build.return_value = {"final_prompt": "test", "meta": {}}
        
        state = {"confirmed_intent": "UNKNOWN"} 
        calc = MagicMock(); calc.name = "calc"
        gen = MagicMock(); gen.name = "generate_media_asset"
        
        tools = [calc, gen]
        
        await run_llm(
            call_id="agent.system",
            variables={},
            state=state,
            tools=tools,
            llms=MagicMock()
        )
        
        bound_tools = self.mock_llm_instance.bind_tools.call_args[0][0]
        bound_names = [t.name for t in bound_tools]
        
        self.assertIn("calc", bound_names) # SAFE_TOOLS
        self.assertNotIn("generate_media_asset", bound_names)

if __name__ == "__main__":
    unittest.main()
