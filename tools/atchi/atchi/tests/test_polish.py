"""`polish_text`: the first letter of a prose field is capitalised, and nothing else moves."""

import unittest
from unittest import mock

from atchi.nlu import polish

PROSE_TABLE = {"fields": {"text": {"type": "markdown"}, "tags": {"type": "list"}}}


def polished(text: str, field: str = "text") -> str:
    with mock.patch.object(polish.schema, "of", return_value=PROSE_TABLE):
        return polish.polish_text("memo", field, text)


class PolishTest(unittest.TestCase):
    def test_prose_gets_its_first_letter_capitalised(self):
        self.assertEqual(polished("falar com fulano"), "Falar com fulano")

    def test_only_the_first_letter_moves(self):
        self.assertEqual(polished("limpar TR4 e Joao"), "Limpar TR4 e Joao")

    def test_a_text_that_starts_with_a_non_letter_is_left_alone(self):
        self.assertEqual(polished("3 caixas"), "3 caixas")

    def test_a_machine_field_is_the_persons_exactly_as_typed(self):
        self.assertEqual(polished("falar", field="tags"), "falar")


if __name__ == "__main__":
    unittest.main()
