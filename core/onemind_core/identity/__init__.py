# SPDX-License-Identifier: Apache-2.0
"""Household identity (contract §12.6). Importing registers the tables and the settings section."""

from .models import SCHEMA
from .service import AuthContext, IdentityService, carries_sign_in, ctx_of, named_cookie
from .settings import IdentitySettings

__all__ = ["SCHEMA", "AuthContext", "IdentityService", "IdentitySettings", "carries_sign_in", "ctx_of", "named_cookie"]
