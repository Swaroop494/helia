"""Offline, read-only presentation of a Helia run.

Lives outside src/helia on purpose: every file there is part of a run's implementation hash.
Never import helia controller, executor or LLM modules from here.
"""
