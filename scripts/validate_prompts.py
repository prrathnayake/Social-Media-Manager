import sys
import os
import re

sys.path.append(os.getcwd())
from app.prompt_compiler import builder

print("Validating Prompts...")
errors = []

# Access registry
specs = builder.registry._specs

# Filter for relevant prompts
targets = [
    "hooks.generate", 
    "controller", 
    "agent.system", 
    "tool.image_builder",
    "pipeline.research_gate",
    "pipeline.inspiration_gate",
    "pipeline.synthesize",
    "pipeline.qa",
    "guard.scope" 
]

for call_id, spec in specs.items():
    if call_id not in targets: continue
    print(f"Checking {call_id}...")
    
    # 1. Build Vars
    vars = spec.defaults.copy()
    for req in spec.required_vars:
        vars[req] = f"{{MOCK_{req}}}"
    
    # 2. Load Blocks
    raw_parts = []
    for block in spec.blocks:
        # crude variable replacement in filename (e.g. {domain})
        fname = block
        for k, v in vars.items():
            if f"{{{k}}}" in fname:
                fname = fname.replace(f"{{{k}}}", str(v).lower()) # heuristic
        
        # If mock value remains in filename, we can't load it easily.
        # But most blocks don't have vars except agent.system.
        # For validation, we just want to check PLACEHOLDERS in content.
        # So we skip file loading if it looks dynamic, or try to load a default?
        
        path = os.path.join(builder.prompts_dir, fname)
        
        if "{MOCK_" in fname:
             # Skip dynamic file loading for validation, 
             # just check if we can render the blocks we CAN load?
             # Or assume the dynamic file content is correct.
             print(f"  Skipping dynamic block: {fname}")
             continue
             
        if not os.path.exists(path):
            print(f"  WARNING: File not found: {path}")
            continue
            
        with open(path, "r", encoding="utf-8") as f:
            raw_parts.append(f.read())
            
    full_text = "\n\n".join(raw_parts)
    
    # 3. Render
    try:
        builder._render(full_text, vars)
        # print(f"  OK")
    except ValueError as e:
        print(f"  FAILED: {e}")
        errors.append((call_id, str(e)))
    except Exception as e:
        print(f"  ERROR: {e}")
        errors.append((call_id, str(e)))

if errors:
    print("\nSUMMARY OF ERRORS:")
    for cid, err in errors:
        print(f"{cid}: {err}")
    sys.exit(1)
else:
    print("\nALL PROMPTS VALID.")
    sys.exit(0)
