from dataclasses import dataclass
from typing import BinaryIO

from fastapi import FastAPI
from media.api.routes import router

app = FastAPI()
app.include_router(router)


@dataclass
class StoredObject:
    body: bytes
    content_type: str


class InMemoryObjectStorage:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], StoredObject] = {}

    def ready(self) -> bool:
        return True

    def put_object(
        self, *, bucket: str, key: str, body: bytes | BinaryIO, content_type: str
    ) -> None:
        stored_body = body if isinstance(body, bytes) else body.read()
        self.objects[(bucket, key)] = StoredObject(body=stored_body, content_type=content_type)

    def get_object(self, *, bucket: str, key: str) -> tuple[bytes, str]:
        stored = self.objects[(bucket, key)]
        return stored.body, stored.content_type

    def delete_object(self, *, bucket: str, key: str) -> None:
        self.objects.pop((bucket, key), None)
