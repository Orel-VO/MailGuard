from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

MAX_LENGTH = 4096
MAX_BATCH = 100


def nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("Message must contain non-whitespace characters")
    return value


Message = Annotated[
    str,
    Field(min_length=1, max_length=MAX_LENGTH, strict=True),
    AfterValidator(nonblank),
]


class PredictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: Message = Field(examples=["Are we still meeting for lunch?"])


class BatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    messages: list[Message] = Field(min_length=1, max_length=MAX_BATCH)


class Prediction(BaseModel):
    label: Literal["HAM", "SPAM"]
    spam_probability: float = Field(ge=0, le=1)
    threshold: float = Field(ge=0, le=1)
