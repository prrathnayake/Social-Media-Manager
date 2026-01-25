
import os
import sys
import time

# Add project root to path
sys.path.append(os.getcwd())

from app.config import settings
from app.llms import build_llms

def verify_logging():
    print("Initializing LLMs...")
    llms = build_llms(settings)
    
    print("Invoking Chat Model...")
    try:
        resp = llms.chat.invoke("Hello, say 'logging test' and nothing else.")
        print(f"Response: {resp.content}")
    except Exception as e:
        print(f"Error invoking model: {e}")
        return

    # Check log file
    log_path = os.path.join("data", "llm_gateway.log")
    if os.path.exists(log_path):
        print(f"SUCCESS: Gateway log found at {log_path}")
        with open(log_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
            print(f"Log file contains {len(lines)} lines.")
            print("Last line preview:")
            print(lines[-1].strip())
    else:
        print(f"FAILURE: Gateway log not found at {log_path}")

if __name__ == "__main__":
    verify_logging()
