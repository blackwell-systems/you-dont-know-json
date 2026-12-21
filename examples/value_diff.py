"""Compare two decoded values by type as well as by value."""


# tag::differences[]
def differences(old, new, path=""):
    if type(old) is dict and type(new) is dict:
        for name in sorted(old.keys() | new.keys()):
            at = f"{path}/{name}"
            if name not in new or name not in old:
                yield at, "only in one"
            else:
                yield from differences(old[name], new[name], at)
    elif (type(old) is list and type(new) is list
            and len(old) == len(new)):
        for index, pair in enumerate(zip(old, new)):
            yield from differences(*pair, f"{path}/{index}")
    elif type(old) is not type(new) or old != new:
        yield path, old, new
# end::differences[]
