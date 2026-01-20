"""
Import commands module.

This module provides modular import commands for different ForgeRock
configuration types. Each command type is in its own file for better
organization and maintainability.
"""

from .manager import app

__all__ = ["app"]
