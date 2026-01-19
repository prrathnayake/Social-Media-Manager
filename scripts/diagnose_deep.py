import pydantic
import sys
import os

print(f"Pydantic Version: {pydantic.VERSION}")

try:
    import app.config
    print(f"app.config file: {app.config.__file__}")
    from app.config import settings, Settings
    print("Successfully imported app.config")
    print(f"Settings fields: {Settings.model_fields.keys()}")
    print(f"Settings instance keys: {settings.model_dump().keys()}")
    
    if 'encryption_key' in Settings.model_fields:
        print("PASS: encryption_key found in Settings schema")
    else:
        print("FAIL: encryption_key NOT found in Settings schema")
        
    if hasattr(settings, 'encryption_key'):
        print(f"PASS: settings.encryption_key exists: {settings.encryption_key}")
    else:
        print("FAIL: settings.encryption_key does NOT exist")
        
except Exception as e:
    print(f"Import failed: {e}")

print("\n--- FILE CONTENT CHECK ---")
with open("app/config.py", "r") as f:
    for i, line in enumerate(f):
        if "encryption_key" in line:
            print(f"{i+1}: {line.strip()}")
