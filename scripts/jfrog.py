#!/usr/bin/env python3
"""Promote an image between JFrog repositories without building it again.

  jfrog.py promote IMAGE TAG SOURCE_REPO TARGET_REPO

Environment: JFROG_URL (https://host/artifactory) and JFROG_TOKEN.
Fails if the digest in the target repository differs from the one that was tested.
"""

import json
import os
import sys
import urllib.error
import urllib.request

MANIFESTS = ", ".join([
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.docker.distribution.manifest.v2+json",
])


class Artifactory:
    def __init__(self, url: str, token: str):
        if not url.startswith(("https://", "http://localhost", "http://127.0.0.1")):
            raise SystemExit("JFROG_URL must use https")
        self.url, self.token = url.rstrip("/"), token

    def call(self, method: str, path: str, body: dict | None = None, headers: dict | None = None):
        request = urllib.request.Request(
            f"{self.url}{path}",
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"} | (headers or {}),
        )
        try:
            return urllib.request.urlopen(request, timeout=30)
        except urllib.error.HTTPError as error:
            raise SystemExit(f"{method} {path}: HTTP {error.code} {error.read().decode(errors='replace')}") from None

    def digest(self, repository: str, image: str, tag: str) -> str:
        path = f"/api/docker/{repository}/v2/{image}/manifests/{tag}"
        with self.call("HEAD", path, headers={"Accept": MANIFESTS}) as response:
            return response.headers["Docker-Content-Digest"]

    def promote(self, image: str, tag: str, source: str, target: str) -> str:
        tested = self.digest(source, image, tag)
        body = {"targetRepo": target, "dockerRepository": image, "tag": tag, "copy": True}
        self.call("POST", f"/api/docker/{source}/v2/promote", body).close()
        promoted = self.digest(target, image, tag)
        if promoted != tested:
            raise SystemExit(f"{target} has {promoted}, but {tested} was tested")
        return promoted


def main() -> None:
    match sys.argv[1:]:
        case ["promote", image, tag, source, target]:
            server = Artifactory(os.environ["JFROG_URL"], os.environ["JFROG_TOKEN"])
            print(f"{target}/{image}:{tag} {server.promote(image, tag, source, target)}")
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
