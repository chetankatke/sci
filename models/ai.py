from dataclasses import dataclass, field
from typing import List, Optional

@dataclass
class Citation:
    source_id: str
    title: str
    uri: Optional[str] = None

@dataclass
class AIResponse:
    text: str
    citations: List[Citation] = field(default_factory=list)
