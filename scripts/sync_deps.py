import tomllib
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYPROJECT_PATH = os.path.join(BASE_DIR, "pyproject.toml")
REQUIREMENTS_PATH = os.path.join(BASE_DIR, "requirements.txt")

def main():
    print(f"Syncing dependencies from {PYPROJECT_PATH} to {REQUIREMENTS_PATH}...")
    
    if not os.path.exists(PYPROJECT_PATH):
        print(f"Error: {PYPROJECT_PATH} does not exist.")
        return

    with open(PYPROJECT_PATH, "rb") as f:
        data = tomllib.load(f)
        
    deps = data.get("project", {}).get("dependencies", [])
    if not deps:
        print("No dependencies found in pyproject.toml!")
        return
        
    print(f"Found {len(deps)} dependencies.")
    
    with open(REQUIREMENTS_PATH, "w", encoding="utf-8") as f:
        f.write("# Generated from pyproject.toml\n")
        f.write("# Do not edit manually. Run scripts/sync_deps.py\n\n")
        for dep in deps:
            f.write(dep + "\n")
            
    print("Done.")

if __name__ == "__main__":
    main()
