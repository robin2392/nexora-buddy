"""The document manifest: a validated, declarative list of documents and their access rules."""
import re
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.models.enums import Department, Role

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


class ManifestError(Exception):
    pass


class DocumentSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=200)
    department: Department
    allowed_roles: list[Role] = Field(min_length=1)
    version: str = Field(min_length=1, max_length=40)
    document_id: str | None = None

    @model_validator(mode="after")
    def _derive_id(self) -> "DocumentSpec":
        if self.document_id is None:
            self.document_id = re.sub(r"[^a-z0-9]+", "-", Path(self.file).stem.lower()).strip("-")
        if not _ID_RE.match(self.document_id):
            raise ValueError(f"invalid document_id '{self.document_id}'")
        self.allowed_roles = sorted(set(self.allowed_roles), key=lambda r: r.value)
        return self


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    documents: list[DocumentSpec]

    @model_validator(mode="after")
    def _unique(self) -> "Manifest":
        ids = [d.document_id for d in self.documents]
        files = [d.file.lower() for d in self.documents]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate document_id in manifest")
        if len(set(files)) != len(files):
            raise ValueError("duplicate file in manifest")
        return self


def load_manifest(path: Path) -> Manifest:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        return Manifest.model_validate(data)
    except FileNotFoundError:
        raise ManifestError(f"Manifest not found: {Path(path).name}") from None
    except (yaml.YAMLError, ValidationError, TypeError) as exc:
        raise ManifestError(f"Invalid manifest {Path(path).name}: {exc}") from exc


def resolve_source(documents_dir: Path, spec: DocumentSpec) -> Path:
    """Resolve spec.file inside documents_dir, refusing anything that escapes it."""
    root = Path(documents_dir).resolve()
    target = (root / spec.file).resolve()
    if not target.is_relative_to(root):
        raise ManifestError(f"Document path escapes the documents directory: {spec.file}")
    return target
