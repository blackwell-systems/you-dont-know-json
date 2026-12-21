"""Five parsers admitted to a deliberately restricted configuration model."""
import json
import math
import tomllib

import hjson
import json5
import yaml
from yaml.tokens import AliasToken, AnchorToken, DirectiveToken, TagToken

from rpc_protocol import unique_members, decode

MAX_SOURCE = 32_768
MAX_DEPTH = 32
MAX_NODES = 4096


class ConfigError(ValueError):
    pass


class ConfigLoader(yaml.SafeLoader):
    """Selected PyYAML resolver plus explicit mapping admission."""


# tag::yaml-mapping[]
def string_mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if type(key) is not str or key == "<<":
            raise ConfigError("only ordinary string keys admitted")
        if key in result:
            raise ConfigError("duplicate YAML key")
        result[key] = loader.construct_object(value_node)
    return result


ConfigLoader.add_constructor(
    "tag:yaml.org,2002:map", string_mapping
)
# end::yaml-mapping[]


def yaml_profile(text):
    # This profile forbids graph features and explicit tag/dialect choices.
    for token in yaml.scan(text, Loader=yaml.SafeLoader):
        if isinstance(token, (AliasToken, AnchorToken,
                              DirectiveToken, TagToken)):
            raise ConfigError("YAML feature outside profile")
    return yaml.load(text, Loader=ConfigLoader)


def check_tree(value):
    """Check a materialized tree, not an allocation limit on the parser."""
    pending = [(value, 0)]
    count = 0
    while pending:
        item, depth = pending.pop()
        count += 1
        if count > MAX_NODES or depth > MAX_DEPTH:
            raise ConfigError("configuration tree too large")
        kind = type(item)
        if kind is dict:
            for k, v in item.items():
                if type(k) is not str:
                    raise ConfigError("non-string key")
                k.encode("utf-8")
                pending.append((v, depth + 1))
        elif kind is list:
            pending.extend((v, depth + 1) for v in item)
        elif kind is str:
            item.encode("utf-8")
        elif kind is int:
            if abs(item) > 2**53 - 1:
                raise ConfigError("integer outside selected range")
        elif kind is float:
            if not math.isfinite(item):
                raise ConfigError("non-finite number")
        elif item is not None and kind is not bool:
            raise ConfigError("non-JSON value")


# tag::parse-config[]
def parse_config(kind, body):
    if len(body) > MAX_SOURCE:
        raise ConfigError("source too large")
    try:
        text = body.decode("utf-8")
        if kind == "json":
            value = decode(body)
        elif kind == "json5":
            value = json5.loads(text, allow_duplicate_keys=False)
        elif kind == "hjson":
            value = hjson.loads(text, object_pairs_hook=unique_members)
        elif kind == "yaml":
            value = yaml_profile(text)
        elif kind == "toml":
            value = tomllib.loads(text)
        else:
            raise ConfigError("unsupported format")
        if type(value) is not dict:
            raise ConfigError("root must be an object")
        check_tree(value)
    except (ValueError, TypeError, IndexError,
            RecursionError, yaml.YAMLError):
        raise ConfigError("configuration source rejected") from None
    return value
# end::parse-config[]


def stable_bytes(value):
    check_tree(value)
    return json.dumps(value, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")


def observations():
    print("YAML raw:", yaml.safe_load(
        "no: Norway\nversion: 1.20\nport: 08080\nmask: 010\n"))
    print("Hjson raw:", hjson.loads("{name: SocialDev # note\n}")["name"])
    print("TOML raw:", tomllib.loads("released = 2026-12-20")["released"])
    try:
        parse_config("json5", b"{budget: Infinity}")
    except ConfigError:
        print("JSON5 nonfinite: rejected by the shared value model")


if __name__ == "__main__":
    observations()
