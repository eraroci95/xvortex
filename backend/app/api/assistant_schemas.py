from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Scope = Literal["loans", "paper", "market"]
MAX_MESSAGES = 20
MAX_MESSAGE_CHARS = 4000
MAX_TOTAL_CHARS = 20000


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)

    @field_validator("content")
    @classmethod
    def _content(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Message must not be blank.")
        return v


class ChatIn(BaseModel):
    """The whole conversation so far, held by the browser; nothing is stored on the server."""
    messages: list[ChatMessage] = Field(min_length=1, max_length=MAX_MESSAGES)
    scopes: list[Scope] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def _shape(self):
        roles = [m.role for m in self.messages]
        if roles[0] != "user" or roles[-1] != "user" or any(a == b for a, b in zip(roles, roles[1:])):
            raise ValueError("Messages must alternate between you and the assistant, starting and ending with you.")
        if sum(len(m.content) for m in self.messages) > MAX_TOTAL_CHARS:
            raise ValueError("The conversation is too long. Start a new one.")
        self.scopes = list(dict.fromkeys(self.scopes))
        return self


class ContextIn(BaseModel):
    scopes: list[Scope] = Field(default_factory=list, max_length=3)


class ContextOut(BaseModel):
    text: str


class ChatOut(BaseModel):
    reply: str
    truncated: bool
    scopes: list[str]
    model: str


class AssistantStatus(BaseModel):
    enabled: bool
    model: str
    messages_per_hour: int
