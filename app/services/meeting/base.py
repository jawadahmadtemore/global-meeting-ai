from abc import ABC, abstractmethod
from dataclasses import dataclass

class MeetingProviderError(Exception): pass
class MeetingNotConfigured(MeetingProviderError): pass

@dataclass
class ProviderBot:
    id: str; status: str; raw: dict

class MeetingProvider(ABC):
    name = "base"
    @abstractmethod
    async def create_bot(self, meeting_url: str, bot_name: str, webhook_url: str = "") -> ProviderBot: ...
    @abstractmethod
    async def get_bot(self, bot_id: str) -> ProviderBot: ...
    @abstractmethod
    async def leave_bot(self, bot_id: str) -> None: ...
    @abstractmethod
    async def get_transcript(self, bot_id: str) -> list[dict]: ...
