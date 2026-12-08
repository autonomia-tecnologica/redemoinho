"""Deterministic threat model of the defined state (MITRE ATT&CK).

Reads only files: the pinned STIX bundles, the derived catalog, the model files and the
repository state. No network outside `fetch`, no LLM, same input gives the same output.
"""
