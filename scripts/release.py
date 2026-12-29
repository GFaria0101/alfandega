#!/usr/bin/env python3
"""Move a release forward by editing the ArgoCD application in the config repository.

  release.py FILE deploy  VERSION          run VERSION for all traffic, without a canary
  release.py FILE canary  VERSION WEIGHT   run VERSION beside the current one, with WEIGHT % of the traffic
  release.py FILE promote                  the canary becomes the only version
  release.py FILE abort                    remove the canary
  release.py FILE current                  print the stable version

An application has a single chart version. While a canary runs, it is the chart of the canary, so a chart
change must work with the previous image too. "abort" goes back to the previous chart as well.
"""

import sys
from pathlib import Path

import yaml

NO_CANARY = {"enabled": False, "tag": "", "weight": 0}


class ReleaseError(Exception):
    pass


def apply(application: dict, action: str, *arguments: str) -> str:
    """Change the application in place and return the commit message."""
    source = application["spec"]["source"]
    values = source["helm"]["valuesObject"]
    stable, canary = values["image"]["tag"], values["canary"]

    match action, arguments:
        case "deploy", (version,):
            source["targetRevision"] = values["image"]["tag"] = version
            values["canary"] = dict(NO_CANARY)
            return f"deploy {version}"
        case "canary", (version, weight):
            if not weight.isdecimal() or not 0 <= int(weight) <= 100:
                raise ReleaseError(f"weight must be between 0 and 100, not {weight}")
            if version == stable:
                raise ReleaseError(f"{version} is already the stable version")
            if canary["enabled"] and canary["tag"] != version:
                raise ReleaseError(f"canary {canary['tag']} is still running; promote or abort it first")
            source["targetRevision"] = version
            values["canary"] = {"enabled": True, "tag": version, "weight": int(weight)}
            return f"canary {version} at {weight}%"
        case "promote", ():
            if not canary["enabled"]:
                raise ReleaseError("there is no canary to promote")
            source["targetRevision"] = values["image"]["tag"] = canary["tag"]
            values["canary"] = dict(NO_CANARY)
            return f"promote {canary['tag']} (was {stable})"
        case "abort", ():
            if not canary["enabled"]:
                raise ReleaseError("there is no canary to abort")
            source["targetRevision"] = stable
            values["canary"] = dict(NO_CANARY)
            return f"abort canary {canary['tag']}, stay on {stable}"
    raise ReleaseError(__doc__)


def main(arguments: list[str]) -> None:
    if len(arguments) < 2:
        raise SystemExit(__doc__)
    file, action, *rest = arguments
    path = Path(file)
    application = yaml.safe_load(path.read_text(encoding="utf-8"))
    if action == "current":
        print(application["spec"]["source"]["helm"]["valuesObject"]["image"]["tag"])
        return
    try:
        message = apply(application, action, *rest)
    except ReleaseError as error:
        raise SystemExit(str(error)) from None
    path.write_text(yaml.safe_dump(application, sort_keys=False), encoding="utf-8")
    print(message)


if __name__ == "__main__":
    main(sys.argv[1:])
