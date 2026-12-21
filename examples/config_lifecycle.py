"""A local configuration lifecycle. No external effects or secrets."""
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import argparse
import re
from threading import Lock
import json

from jsonschema import Draft202012Validator
from config_formats import ConfigError, check_tree, stable_bytes


# tag::helpers[]
def obj(properties, required=None):
    if required is None:
        required = list(properties)
    return {"type": "object", "properties": properties,
            "required": required,
            "additionalProperties": False}


def integer(low, high):
    return {"type": "integer", "minimum": low, "maximum": high}
# end::helpers[]


# tag::config-schema[]
SCHEMA = obj({
    "version": {"const": 1, "type": "integer"},
    "server": obj({
        "port": integer(1, 65535),
        "timeout_ms": integer(100, 60_000),
    }),
    "worker": obj({
        "concurrency": integer(1, 64),
        "max_pending": integer(1, 256),
        "queues": {"type": "array", "minItems": 1, "maxItems": 8,
                   "uniqueItems": True,
                   "items": {
                       "type": "string",
                       "enum": ["profiles", "exports"]}},
    }),
    "log": obj({
        "level": {"enum": ["debug", "info", "warn", "error"]},
        "note": {"type": ["string", "null"], "maxLength": 120},
    }, ["level"]),
    "security": obj({
        "credential_ref": {"type": "string",
                           "enum": ["secret:profiles-dev",
                                    "secret:profiles-prod"]},
    }),
})
# end::config-schema[]


# tag::partial[]
def partial(schema):
    """Let a layer omit settings; keep every other rule."""
    result = deepcopy(schema)
    if result.get("type") == "object":
        result.pop("required", None)
        result["properties"] = {
            key: partial(value)
            for key, value in result["properties"].items()
        }
    return result


Draft202012Validator.check_schema(SCHEMA)
FULL = Draft202012Validator(SCHEMA)
FRAGMENT = Draft202012Validator(partial(SCHEMA))
# end::partial[]


# tag::validate[]
def validate(validator, value):
    # Deliberately do not echo data or schema diagnostics into logs.
    if not validator.is_valid(value):
        raise ConfigError("configuration contract rejected")
    # jsonschema accepts 4.0 as an integer mathematically. This profile
    # also requires integer fields to be exact runtime ints.
    if type(value) is dict:
        exact_integers(value, validator.schema)


def exact_integers(value, schema):
    if schema.get("type") == "integer" and type(value) is not int:
        raise ConfigError("integer required")
    if type(value) is dict:
        for key, item in value.items():
            exact_integers(item, schema["properties"][key])
# end::validate[]


# tag::defaults[]
DEFAULTS = {
    "version": 1,
    "server": {"port": 8080, "timeout_ms": 1000},
    "worker": {"concurrency": 4, "max_pending": 8,
               "queues": ["profiles", "exports"]},
    "log": {"level": "info", "note": "local development"},
    "security": {"credential_ref": "secret:profiles-dev"},
}
# end::defaults[]


# tag::merge-config[]
def overlay(target, patch, source, provenance, path=()):
    for key, value in patch.items():
        at = path + (key,)
        if type(value) is dict:
            child = target.setdefault(key, {})
            overlay(child, value, source, provenance, at)
        else:
            target[key] = deepcopy(value)
            # Arrays are complete leaves; null is a value, not deletion.
            provenance[at] = source
# end::merge-config[]


# tag::env-config[]
def env_fragment(env):
    rules = {
        "SOCIALDEV_PORT": ("server", "port", True),
        "SOCIALDEV_WORKERS": ("worker", "concurrency", True),
        "SOCIALDEV_LOG_LEVEL": ("log", "level", False),
    }
    result = {}
    for name, text in env.items():
        if not name.startswith("SOCIALDEV_"):
            continue
        if name not in rules:
            raise ConfigError("unknown configuration environment key")
        section, key, numeric = rules[name]
        if numeric:
            if not re.fullmatch(r"[0-9]{1,5}", text):
                raise ConfigError("invalid environment integer")
            value = int(text)
        else:
            value = text
        result.setdefault(section, {})[key] = value
    return result
# end::env-config[]


# tag::flag-config[]
def flag_fragment(arguments):
    parser = argparse.ArgumentParser(
        argument_default=argparse.SUPPRESS)
    parser.add_argument("--workers", type=int)
    parser.add_argument("--log-level")
    given = vars(parser.parse_args(arguments))
    result = {}
    if "workers" in given:
        result["worker"] = {"concurrency": given["workers"]}
    if "log_level" in given:
        result["log"] = {"level": given["log_level"]}
    return result
# end::flag-config[]


# tag::resolve-config[]
def resolve(layers):
    value, provenance = {}, {}
    for source, patch in layers:
        check_tree(patch)
        validate(FRAGMENT, patch)
        overlay(value, patch, source, provenance)
    validate(FULL, value)
    w = value["worker"]
    if w["max_pending"] < w["concurrency"]:
        raise ConfigError("pending capacity below concurrency")
    return value, provenance
# end::resolve-config[]


# tag::snapshot[]
@dataclass(frozen=True)
class Snapshot:
    generation: int
    data: bytes
    fingerprint: str
    provenance: tuple

    def value(self):
        return json.loads(self.data)


def prepare(layers, generation):
    value, provenance = resolve(layers)
    data = stable_bytes(value)
    return Snapshot(generation, data, sha256(data).hexdigest(),
                    tuple(sorted(provenance.items())))
# end::snapshot[]


# tag::store[]
class Store:
    def __init__(self, initial):
        self._lock = Lock()
        self._active = prepare(initial, 0)

    def active(self):
        with self._lock:
            return self._active
    # end::store[]

    # tag::activate-config[]
    def reload(self, layers, expected_generation):
        candidate = prepare(layers, expected_generation + 1)
        with self._lock:
            if self._active.generation != expected_generation:
                raise ConfigError("stale generation")
            self._active = candidate
            return self._active
    # end::activate-config[]


def observations():
    # tag::layers[]
    layers = [
        ("defaults", DEFAULTS),
        ("deployment", {"server": {"port": 9090},
                        "worker": {"queues": ["exports"]}}),
        ("environment", env_fragment({"SOCIALDEV_PORT": "9443"})),
        ("flags", {"log": {"level": "warn", "note": None}}),
    ]
    value, origins = resolve(layers)
    # end::layers[]
    print("effective:", stable_bytes(value).decode())
    print("port origin:", origins[("server", "port")])
    # tag::opening[]
    layers = [("defaults", DEFAULTS),
              ("file", {"worker": {"concurrency": 12}})]
    try:
        resolve(layers)
    except ConfigError as error:
        print("file alone:", error)
    layers.append(("environment",
                   env_fragment({"SOCIALDEV_WORKERS": "4"})))
    value, origins = resolve(layers)
    print("with the environment:", value["worker"]["concurrency"],
          "from", origins["worker", "concurrency"])
    # end::opening[]
    layers = [("defaults", DEFAULTS)]
    store = Store(layers)
    try:
        store.reload(layers + [("bad", {"worker": {"concurrency": 12}})], 0)
    except ConfigError:
        print("failed candidate; active generation:", store.active().generation)
    print("accepted generation:", store.reload(layers, 0).generation)


if __name__ == "__main__":
    observations()
