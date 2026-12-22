"""Document access control: the single place that decides who may see which chunk.

Model: every document has an access list of *principals* (strings such as "role:HR"). The caller (a
`Principal`, always built from the authenticated session) holds a set of principals too. A chunk is visible
when the two sets intersect. Today the only principal type is the role. Department-level or per-user
permissions are added by (a) emitting more strings from `Principal.acl_principals` and (b) listing them in a
document's ACL; neither retrieval nor the vector store needs to change.

Chroma metadata cannot store lists, so each ACL entry is stored as a boolean flag on every chunk,
e.g. {"acl_role_HR": True}. Enforcement happens twice: `build_where` filters inside the vector query and
`is_authorized` re-checks every chunk afterwards. Both fail closed.
"""
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from app.models.enums import Role


class AccessDeniedError(Exception):
    """The caller has no valid principals, so nothing may be returned."""


@dataclass(frozen=True)
class Principal:
    """Who is asking. Construct ONLY from the authenticated session user, never from request data."""

    user_id: int
    role: str

    @classmethod
    def from_user(cls, user) -> "Principal":
        return cls(user_id=user.id, role=str(user.role))

    def acl_principals(self) -> list[str]:
        if self.role not in {r.value for r in Role}:
            return []
        return [role_principal(self.role)]


def role_principal(role: str) -> str:
    return f"role:{role}"


def flag_key(principal: str) -> str:
    return "acl_" + re.sub(r"[^A-Za-z0-9]+", "_", principal).strip("_")


def acl_flags(principals: Iterable[str]) -> dict[str, bool]:
    """Metadata flags stored on every chunk of a document."""
    return {flag_key(p): True for p in principals}


def build_where(principal: Principal) -> dict:
    """Chroma `where` filter limiting a query to chunks the caller may read. Never returns an empty filter."""
    clauses = [{flag_key(p): {"$eq": True}} for p in principal.acl_principals()]
    if not clauses:
        raise AccessDeniedError("No valid access principals for this user.")
    return clauses[0] if len(clauses) == 1 else {"$or": clauses}


def is_authorized(principal: Principal, metadata: Mapping | None) -> bool:
    """Second line of defence applied to every chunk before it leaves the retrieval layer."""
    if not metadata:
        return False
    return any(metadata.get(flag_key(p)) is True for p in principal.acl_principals())
