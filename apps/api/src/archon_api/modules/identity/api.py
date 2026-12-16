"""Public interface for the identity module."""

from archon_api.core.auth import AuthProvider, Principal, VerifiedToken
from archon_api.modules.identity.dependencies import get_current_user
from archon_api.modules.identity.router import router
from archon_api.modules.identity.service import AuthenticatedUser

__all__ = [
    "AuthProvider",
    "AuthenticatedUser",
    "Principal",
    "VerifiedToken",
    "get_current_user",
    "router",
]
