
import sys
import os
from app.config import settings

print(f"Config File: {os.path.abspath(sys.modules['app.config'].__file__)}")

try:
    val = settings.encryption_key
    print(f"SUCCESS: encryption_key = '{val}'")
except AttributeError as e:
    print(f"FAILURE: {e}")
    print("Keys:", settings.model_dump().keys())
