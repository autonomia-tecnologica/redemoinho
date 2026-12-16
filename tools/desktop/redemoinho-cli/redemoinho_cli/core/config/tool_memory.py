"""Memory of each AI tool forced off by the harness (decision har-202, backlog item 530).

The harness owns the tool's own memory setting: the person does not edit the tool configuration,
and a profile cannot re-enable it. A new tool in `profiles.HARNESSES` without an entry here fails
the security policy test instead of silently keeping its memory on.
"""
import copy

TOOL_MEMORY_SETTINGS = {
    "claude": {
        "autoMemoryEnabled": False,
        "autoDreamEnabled": False,
    },
}


def memory_off(harness):
    """A copy of the forced memory settings of `harness`; raises KeyError for an uncovered tool."""
    return copy.deepcopy(TOOL_MEMORY_SETTINGS[harness])
