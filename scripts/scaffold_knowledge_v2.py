import os
import shutil

BASE_DIR = r"c:\Users\pasan\OneDrive\Desktop\Social-Media-Manager\knowledge"

MIGRATIONS = {
    "branding_essentials": "branding",
    "social_media_strategy": "content_strategy",
    "copywriting_frameworks": "content_creation",
    "ad_compliance": "compliance"
}

STRUCTURE = {
    "branding": [
        "brand_voice_rules.md", "visual_identity_basics.md", "brand_messaging_framework.md", "brand_consistency_checklist.md", 
        "README.md", "checklists.md", "templates.md", "pitfalls.md"
    ],
    "content_strategy": [
        "content_pillars_playbook.md", "campaign_planning_steps.md", "posting_cadence_guidelines.md", "hook_types_library.md",
        "README.md", "checklists.md", "templates.md", "pitfalls.md"
    ],
    "content_creation": [
        "platform_caption_patterns.md", "short_video_script_frameworks.md", "cta_library.md",
        "README.md", "checklists.md", "templates.md", "pitfalls.md"
    ],
    "ecommerce": [
        "product_post_template.md", "pricing_promo_rules.md", "review_content_quality.md", "people_first_content_principles.md",
        "README.md", "checklists.md", "templates.md", "pitfalls.md"
    ],
    "ads": [
         "ad_copy_frameworks.md", "ad_creative_checklist.md", "ad_testing_variants.md",
         "README.md", "checklists.md", "templates.md", "pitfalls.md"
    ],
    "compliance": [
        "influencer_disclosure_rules.md", "meta_branded_content_rules.md", "linkedin_ads_policy_summary.md", "x_ads_policy_summary.md",
        "README.md", "checklists.md", "templates.md", "pitfalls.md"
    ],
    "platform_playbooks": [
        "x_playbook.md", "linkedin_playbook.md", "instagram_playbook.md", "tiktok_playbook.md",
        "README.md", "checklists.md", "templates.md", "pitfalls.md"
    ],
    "community_management": [
        "reply_templates.md", "tone_under_pressure.md", "escalation_rules.md",
        "README.md", "checklists.md", "templates.md", "pitfalls.md"
    ],
    "analytics": [
        "metrics_definitions.md", "postmortem_template.md", "iteration_rules.md",
        "README.md", "checklists.md", "templates.md", "pitfalls.md"
    ],
    "accessibility": [
        "alt_text_rules.md",
        "README.md", "checklists.md", "templates.md", "pitfalls.md"
    ],
    "ops_workflow": [
        "README.md", "checklists.md", "templates.md", "pitfalls.md"
    ]
}

def run():
    print(f"Scaffolding Knowledge in: {BASE_DIR}")
    if not os.path.exists(BASE_DIR):
        print(f"Error: Base directory {BASE_DIR} does not exist.")
        return

    # 1. Migrations
    for old, new in MIGRATIONS.items():
        old_path = os.path.join(BASE_DIR, old)
        new_path = os.path.join(BASE_DIR, new)
        
        if os.path.exists(old_path):
            if not os.path.exists(new_path):
                os.rename(old_path, new_path)
                print(f"[MIGRATE] Renamed '{old}' -> '{new}'")
            else:
                print(f"[MERGE] '{new}' already exists. Moving content from '{old}'...")
                for item in os.listdir(old_path):
                    s = os.path.join(old_path, item)
                    d = os.path.join(new_path, item)
                    if not os.path.exists(d):
                        try:
                            shutil.move(s, d)
                            print(f"  Moves {item}")
                        except Exception as e:
                            print(f"  Error moving {item}: {e}")
                # Remove empty old dir
                try:
                    os.rmdir(old_path)
                    print(f"  Removed empty '{old}'")
                except:
                    print(f"  Could not remove '{old}' (not empty?)")

    # 2. Scaffolding
    for folder, files in STRUCTURE.items():
        dir_path = os.path.join(BASE_DIR, folder)
        os.makedirs(dir_path, exist_ok=True)
        print(f"[CHECK] Folder '{folder}'")
        
        for file in files:
            f_path = os.path.join(dir_path, file)
            if not os.path.exists(f_path):
                with open(f_path, "w", encoding="utf-8") as f:
                    title = file.replace('.md', '').replace('_', ' ').title()
                    f.write(f"# {title}\n\n<!-- ID: {folder}.{file} -->\n\nTODO: Add specific guidelines for {title}.\n")
                print(f"  + Created '{file}'")

if __name__ == "__main__":
    run()
