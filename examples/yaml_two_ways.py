"""Read the same YAML file with PyYAML."""
# tag::load[]
import yaml

with open("two-ways.yaml", encoding="utf-8") as source:
    for name, value in yaml.safe_load(source).items():
        print(name, repr(value))
# end::load[]
