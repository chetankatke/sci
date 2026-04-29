from dataclasses import dataclass
from typing import Optional

@dataclass
class Judgment:
    diary_number: str
    case_number: str
    petitioner: str
    respondent: str
    judgment_date: str
    pdf_url: str
    local_path: Optional[str] = None
    neutral_citation: Optional[str] = None

    def __post_init__(self):
        # Normalize fields if necessary
        self.diary_number = self.diary_number.strip()
        self.case_number = self.case_number.strip()
        self.petitioner = self.petitioner.strip()
        self.respondent = self.respondent.strip()
        self.judgment_date = self.judgment_date.strip()
