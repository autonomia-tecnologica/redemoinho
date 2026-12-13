"""Migration of the old settings.json to config.yaml: offered, never done on its own."""
from redemoinho_cli.base import yaml_min
from redemoinho_cli.core.config import store


def needs_migration():
    """True when only the old settings.json exists; migration is offered, never done on its own."""
    target = store.config_path()
    return target.suffix != ".json" and not target.exists() and store.legacy_path().exists()


def migrate_config():
    """Write config_path() as YAML from the old settings.json, after reading the YAML back and checking
    it is equal. Does not change or delete the JSON. Returns the written path."""
    data = store._read_file(store.legacy_path())
    text = yaml_min.dumps(data)
    if yaml_min.loads(text) != data:
        raise ValueError("YAML does not read back to the same config")
    destination = store.config_path()
    if destination.exists():
        raise FileExistsError(str(destination))
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_name(destination.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(destination)
    return destination
