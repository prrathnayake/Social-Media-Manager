import os
import shutil
import sys
from pathlib import Path

def hard_reset():
    """
    Completely wipes all application data (Memory, Projects, Logs).
    Use this ONLY if you want to start as a brand-new application.
    """
    print("\n!!! WARNING: TOTAL DATA RESET !!!")
    print("\033[33mThis will permanently delete:\033[0m")
    print(" - All Project Data (Memory, Research, RAG)")
    print(" - All Conversation History")
    print(" - All Audit Logs and LLM Gateway Logs")
    print(" - All Test Caches and Temp Files")
    print("\n\033[36mYour .env and Virtual Environment (venv) will be preserved.\033[0m")

    choice = input("\nAre you ABSOLUTELY sure you want to proceed? (Type 'RESET' to confirm): ")

    if choice != "RESET":
        print("\n\033[32mReset aborted. No files were deleted.\033[0m")
        return

    root_dir = Path(__file__).parent.parent
    
    targets = [
        "data",
        "chats",
        "logs",
        "runs",
        "memory_faiss",
        "rag_faiss",
        "rag_faiss_global",
        "assets",
        ".pytest_cache",
        "build",
        "dist",
        "remotion_video_generator/out",
        "remotion_video_generator/node_modules"
    ]

    print("\n\033[31mStarting Hard Reset...\033[0m")

    # 1. Delete main directories
    for target in targets:
        target_path = root_dir / target
        if target_path.exists():
            print(f"\033[33mDeleting: {target}\033[0m")
            if target_path.is_dir():
                try:
                    shutil.rmtree(target_path)
                except Exception as e:
                    print(f"Failed to delete {target}: {e}")
            else:
                try:
                    os.remove(target_path)
                except Exception as e:
                    print(f"Failed to delete {target}: {e}")

    # 2. Recursive cleanup (__pycache__, etc.)
    for path in root_dir.rglob("__pycache__"):
        if path.is_dir():
            try:
                shutil.rmtree(path)
            except Exception:
                pass
                
    for path in root_dir.rglob("*.egg-info"):
        if path.is_dir():
            try:
                shutil.rmtree(path)
            except Exception:
                pass
                
    for path in root_dir.rglob("*.pyc"):
        try:
            os.remove(path)
        except Exception:
            pass

    print("\n\033[32mSUCCESS: The application has been hard-reset.\033[0m")
    print("The next time you run 'agent.py', it will be a completely fresh instance.")

if __name__ == "__main__":
    hard_reset()
