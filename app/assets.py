from __future__ import annotations
from typing import List, Dict, Any, Optional
import json
import hashlib
from datetime import datetime
from app.logger import get_logger
from memory.core import MemoryStore

logger = get_logger()

class AssetManager:
    """
    Manages the lifecycle of production assets (images, posts).
    Enables lineage tracking, deduplication, and safe reuse.
    """
    
    def __init__(self, store: MemoryStore):
        self.store = store

    def log_generated_asset(self, type: str, content: str, metadata: Dict[str, Any], 
                           parent_id: Optional[int] = None, source: str = "generated") -> int:
        """
        Log a newly generated asset.
        Computes hash to prevent duplicates.
        """
        # 1. Compute Hash
        asset_str = f"{type}:{content}:{json.dumps(metadata, sort_keys=True)}"
        asset_hash = hashlib.md5(asset_str.encode()).hexdigest()
        
        # 2. Check Dedup? (Optional, maybe just allow log)
        # For now, we log everything lineally.
        
        # 3. Log
        asset_id = self.store.log_asset(
            asset_type=type,
            content=content,
            metadata=json.dumps(metadata),
            status="pending", # Must be approved by user or auto-approve policy
            asset_hash=asset_hash,
            parent_id=parent_id,
            source=source
        )
        logger.info(f"Logged asset {asset_id} (type={type}, hash={asset_hash[:8]})")
        return asset_id

    def approve_asset(self, asset_id: int) -> bool:
        """Mark an asset as safe for reuse."""
        return self.store.update_asset_status(asset_id, "approved")

    def reject_asset(self, asset_id: int) -> bool:
        """Mark an asset as rejected (never reuse)."""
        return self.store.update_asset_status(asset_id, "rejected")

    def find_reusable_asset(self, type: str, requirements: Dict[str, Any] = None) -> Optional[Dict[str, Any]]:
        """
        Find the most recent APPROVED asset matching criteria.
        Criteria matching is simple for now (latest of type).
        """
        assets = self.store.get_assets_by_type(type, limit=5, only_approved=True)
        if not assets:
            return None
            
        # Return latest
        # Asset: (id, content, metadata, status)
        latest = assets[0]
        return {
            "id": latest[0],
            "content": latest[1],
            "metadata": json.loads(latest[2]),
            "status": latest[3]
        }
