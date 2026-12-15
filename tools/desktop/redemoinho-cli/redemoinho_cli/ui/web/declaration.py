"""The page declaration of an app: closed format, so an unknown key is refused."""

import json

SECTION_KEYS = {
    "steps": {"id", "type", "title", "steps", "action", "labels"},
    "arrangement": {"id", "type", "title", "labels"},
    "form": {"id", "type", "title", "fields"},
    "text": {"id", "type", "title", "layout", "field", "action", "labels"},
}
TOP_KEYS = {"schema", "title", "labels", "sections"}
TEXT_KEYS = ("title", "label", "confirm", "placeholder")


class DeclarationError(ValueError):
    pass


def sentence(text):
    """Starts a human text with a capital letter, preserving the rest."""
    if not isinstance(text, str):
        return text
    for index, char in enumerate(text):
        if char.isalpha():
            return text[:index] + char.upper() + text[index + 1:]
    return text


def check(data):
    if not isinstance(data, dict) or set(data) != TOP_KEYS or data["schema"] != 1:
        raise DeclarationError("invalid declaration")
    for section in data["sections"]:
        allowed = SECTION_KEYS.get(section.get("type"))
        if allowed is None or set(section) - allowed or not {"id", "type", "title"} <= set(section):
            raise DeclarationError(f"invalid section {section.get('id')!r}")
    return data


def load(path):
    return check(json.loads(path.read_text(encoding="utf-8")))


def translate(node, text):
    """A copy with every text key replaced by the text the person reads."""
    if isinstance(node, list):
        return [translate(item, text) for item in node]
    if not isinstance(node, dict):
        return node
    result = {}
    for key, value in node.items():
        if key in TEXT_KEYS:
            result[key] = sentence(text(value))
        elif key == "labels":
            result[key] = {name: sentence(text(item)) for name, item in value.items()}
        elif key == "steps":
            result[key] = [sentence(text(item)) for item in value]
        else:
            result[key] = translate(value, text)
    return result
