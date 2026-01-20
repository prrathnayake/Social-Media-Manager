from enum import Enum
from typing import Dict, Any, Optional
import json
from langchain_core.messages import SystemMessage
from langchain_openai import ChatOpenAI
from app.prompt_compiler import builder
from app.logger import get_logger

logger = get_logger()

class Scope(Enum):
    SOCIAL_MEDIA_RELATED = "SOCIAL_MEDIA_RELATED"
    AMBIGUOUS = "AMBIGUOUS"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"

class ScopeGuardian:
    def __init__(self, llm: ChatOpenAI):
        self.llm = llm

    def classify(self, user_input: str) -> Dict[str, Any]:
        """
        Classify the user input into a scope.
        """
        try:
            prompt_data = builder.build(
                call_id="guard.scope",
                variables={"user_input": user_input}
            )
            
            resp = self.llm.invoke([
                SystemMessage(content=prompt_data["final_prompt"])
            ])
            
            # Robust JSON parsing
            content = resp.content.strip()
            if content.startswith("```json"):
                content = content.split("```json")[1]
            if content.endswith("```"):
                content = content.rsplit("```", 1)[0]
                
            data = json.loads(content.strip())
            return data
            
        except Exception as e:
            logger.error(f"Scope classification failed: {e}")
            # Fail open (safe) or closed?
            # User requirement: "Hard guard". So maybe fail to AMBIGUOUS or safe default?
            # Let's default to SOCIAL_MEDIA_RELATED for greetings/short errors to avoid annoying blocks,
            # OR strict default. Given "Unrelated work" concern, maybe AMBIGUOUS is safer.
            return {
                "scope": "AMBIGUOUS",
                "reasoning": "Classification failed due to error.",
                "suggested_redirect": None
            }
