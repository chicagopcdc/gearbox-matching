from pydantic import BaseModel
from typing import Dict, List, Optional

class DeployProdDataResponse(BaseModel):
    status: str
    source_bucket: str
    dest_bucket: str
    promoted_keys: List[str]
    deploy_id: Optional[str] = None
    source_versions: Optional[Dict[str, Optional[str]]] = None
