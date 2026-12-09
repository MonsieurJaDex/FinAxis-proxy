from pydantic import BaseModel

# Backend registration DTOs


class Register(BaseModel):
    url: str
    id: str


class Unregister(BaseModel):
    id: str
