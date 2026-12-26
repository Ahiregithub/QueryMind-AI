from typing import Literal

from pydantic import BaseModel, Field, SecretStr


class ConnectionInput(BaseModel):
    dialect: Literal["mysql", "postgresql"] = "mysql"
    label: str = Field(min_length=1, max_length=100)
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=3306, ge=1, le=65535)
    database: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    username: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_.@-]+$")
    password: SecretStr = Field(min_length=1, max_length=1024)
