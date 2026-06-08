"""
Top-level DBC adapter (thin re-export of models.signal.DBC for now).
In future: full cantools optional path + export helpers.
"""
from .models.signal import DBC as DBC  # type: ignore

__all__ = ["DBC"]
