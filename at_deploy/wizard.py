"""The deploy's Wizard: §7 walked in order, over the words the `cli` already has.

§6 says this artifact is a `cli` and a Wizard, and that here the Wizard is the
natural front, because deploying is a SEQUENCE. Since  the sequence has one
step: the WebApp's container, brought up with `up`. **It draws nothing itself**; what
shows this sequence to a person is TASK-130's, still to come.

**A step is a word, and nothing else.** `run_step` spells the argv a person would
type and hands it to the same dispatch the command line walks (`cli.services`), so
§5's one-way rule is a property of the file.

**A step that did not close does not open the next one**, and "closed" is not the
exit code alone: a machine without Podman exits with the install sentence and leaves
the environment standing nowhere, so the step asks the containers
(`environment.standing`).
"""

from __future__ import annotations

import io
from collections.abc import Callable, Sequence
from contextlib import redirect_stdout
from dataclasses import dataclass

from at_deploy import cli, environment
from at_deploy.environment_base import Ask

# The exit code the `cli` answers a word with, named here so the steps read as
# sentences and not as numbers.
OK = cli.OK


def _ok(code: int) -> bool:
    """The common case: the word's own exit code is what "closed" means."""
    return code == OK


def _up_settled(code: int) -> bool:
    """Whether the environment closed — the container STANDING, not the code alone."""
    return code == OK and environment.standing()


@dataclass(frozen=True)
class Step:
    """One step of §7: the `cli` word it runs, and what it owes the next one.

    `required` is §7's own marking; a required step that did not close holds the
    sequence. `about` is the WORD's own sentence (`deploy.<word>.about`), shared with
    the help.
    """

    word: str
    about: str
    required: bool
    settled: Callable[[int], bool] = _ok


# The sequence. `up` is §7c: the WebApp's container, the one step there is.
STEPS: tuple[Step, ...] = (
    Step("up", "deploy.up.about", True, _up_settled),
)


def run_step(word: str, secret: Ask | None = None) -> tuple[int, str]:
    """Run ONE step and hand back what it said.

    The step IS the `cli`'s word, reached through `container`, which is the door the
    command line reaches it through. `secret` is the Main Key's no-echo reader, and
    everything the word prints comes back as text.
    """
    said = io.StringIO()
    with redirect_stdout(said):
        code = cli.services([word], secret)
    return code, said.getvalue()


class Walk:
    """The sequence, and the rule that holds it back.

    The state lives apart from whatever draws it, so a suite can walk the steps
    without a front to draw them.
    """

    # What `advance` answers, and whatever draws this is what turns each one into
    # an action.
    NEXT = "next"        # there is a step after this one
    FINISH = "finish"    # this was the last one
    BLOCKED = "blocked"  # a required step that did not close

    def __init__(self, steps: Sequence[Step] = STEPS,
                 run: Callable[..., tuple[int, str]] | None = None) -> None:
        self.steps = tuple(steps)
        self._run = run or run_step
        self.index = 0
        self.closed = False

    @property
    def step(self) -> Step:
        return self.steps[self.index]

    @property
    def last(self) -> bool:
        return self.index == len(self.steps) - 1

    def run(self, secret: Ask | None = None) -> tuple[int, str]:
        """Run the current step, and record whether it closed."""
        code, said = self._run(self.step.word, secret)
        self.closed = self.step.settled(code)
        return code, said

    def held(self) -> bool:
        """Whether this step keeps the sequence: a required one that did not close."""
        return self.step.required and not self.closed

    def advance(self) -> str:
        """`next`, `finish`, or the refusal — and never past a held step."""
        if self.held():
            return self.BLOCKED
        if self.last:
            return self.FINISH
        self.index += 1
        self.closed = False
        return self.NEXT
