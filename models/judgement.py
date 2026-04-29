from dataclasses import dataclass, field
from typing import Dict, Any, Optional

@dataclass
class Judgement:
    id: str
    text: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    summary: Optional[str] = None

@dataclass
class SearchResult:
    id: str
    metadata: Dict[str, Any]
    snippet: str
    full_text: str
    score: Optional[float] = None
