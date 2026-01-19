"""
Preferences and Templates Manager
Handles loading and saving of user preferences and content templates.
Stores data in JSON files within the project directory.
"""
import json
import os
from typing import Dict, Any, Optional
from app.logger import get_logger

logger = get_logger()

class PreferencesManager:
    def __init__(self, project_dir: str):
        self.project_dir = project_dir
        self.prefs_path = os.path.join(project_dir, "preferences.json")
        self.context_path = os.path.join(project_dir, "context.json")
        self.templates_dir = os.path.join(project_dir, "templates")
        self._ensure_files()

    def _ensure_files(self):
        """Ensure preference, context files and template directory exist."""
        if not os.path.exists(self.prefs_path):
            self.save_preferences({})
        
        if not os.path.exists(self.context_path):
            self.save_context({})
            
        if not os.path.exists(self.templates_dir):
            os.makedirs(self.templates_dir)
            # Default templates as files
            defaults = {
                "twitter_post": "Write a Twitter post about {topic}. Keep it under 280 chars. Use hashtags: {hashtags}.",
                "instagram_caption": "Write an engaging Instagram caption for {topic}. tone: {tone}.",
            }
            self.save_templates(defaults)

    def load_preferences(self) -> Dict[str, Any]:
        """Load user preferences."""
        try:
            with open(self.prefs_path, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading preferences: {e}")
            return {}

    def save_preferences(self, prefs: Dict[str, Any]):
        """Save user preferences."""
        try:
            with open(self.prefs_path, 'w') as f:
                json.dump(prefs, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving preferences: {e}")

    def load_context(self) -> Dict[str, Any]:
        """Load context data."""
        try:
            with open(self.context_path, 'r') as f:
                return json.load(f)
        except Exception as e:
            return {}

    def save_context(self, context: Dict[str, Any]):
        """Save context data."""
        try:
            with open(self.context_path, 'w') as f:
                json.dump(context, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving context: {e}")

    def get_template(self, template_name: str) -> Optional[str]:
        """Retrieve a specific prompt template from file."""
        # Try .txt first, then .json, then assume raw path
        candidates = [
            f"{template_name}.txt",
            f"{template_name}.json",
            template_name
        ]
        
        for fname in candidates:
            path = os.path.join(self.templates_dir, fname)
            if os.path.exists(path):
                try:
                    with open(path, 'r') as f:
                        return f.read()
                except Exception as e:
                    logger.error(f"Error loading template {fname}: {e}")
        
        return None

    def save_templates(self, templates: Dict[str, str]):
        """Save templates as individual files."""
        if not os.path.exists(self.templates_dir):
            os.makedirs(self.templates_dir)
            
        for name, content in templates.items():
            fname = f"{name}.txt"
            path = os.path.join(self.templates_dir, fname)
            try:
                with open(path, 'w') as f:
                    f.write(content)
            except Exception as e:
                logger.error(f"Error saving template {name}: {e}")
