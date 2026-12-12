"""Source adapters: each maps one source's published contract to the canonical schema (varlab.canonical).

Register an adapter in ADAPTERS. Tests register synthetic sources with `register`.
"""
from .dblab_gbgb import ADAPTER as DBLAB_GBGB

ADAPTERS = {DBLAB_GBGB.name: DBLAB_GBGB}


def register(adapter):
    ADAPTERS[adapter.name] = adapter
    return adapter


def get(name):
    try:
        return ADAPTERS[name]
    except KeyError:
        raise KeyError(f"unknown source {name!r}; known: {sorted(ADAPTERS)}") from None
