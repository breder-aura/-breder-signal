from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Theme = Literal[
    "IA", "Agentes", "Automação", "Design", "Educação", "Futuro do trabalho", "Fora do radar"
]
Score = Literal[1, 2, 3, 4, 5]


class Item(BaseModel):
    title: str
    url: str
    source: str
    published: datetime
    summary: str = ""


class Analysis(BaseModel):
    id: int = Field(description="O id do item analisado, copiado da entrada")
    theme: Theme
    relevance: Score = Field(description="Potencial de gerar ou mudar negócios, de 1 a 5")
    novelty: Score = Field(description="Quanto foge do que já é conhecido, de 1 a 5")
    summary: str = Field(description="O que aconteceu, em uma frase, em português")
    so_what: str = Field(description="Oportunidade ou risco de negócio, em até duas frases")


class AnalysisBatch(BaseModel):
    analyses: list[Analysis]


class Signal(BaseModel):
    item: Item
    analysis: Analysis

    @property
    def score(self) -> int:
        """Relevância pesa o dobro: novidade sem uso prático não é prioridade."""
        return 2 * self.analysis.relevance + self.analysis.novelty
