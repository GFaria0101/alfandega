import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import jfrog
import release


def application(stable="1.0.0", canary=None, weight=0):
    return {"spec": {"source": {"targetRevision": canary or stable, "helm": {"valuesObject": {
        "image": {"tag": stable},
        "canary": {"enabled": bool(canary), "tag": canary or "", "weight": weight},
    }}}}}


def state(app):
    source = app["spec"]["source"]
    values = source["helm"]["valuesObject"]
    return source["targetRevision"], values["image"]["tag"], values["canary"]


def test_canary_grows_and_is_promoted():
    app = application()
    release.apply(app, "canary", "1.0.1", "10")
    release.apply(app, "canary", "1.0.1", "50")
    assert state(app) == ("1.0.1", "1.0.0", {"enabled": True, "tag": "1.0.1", "weight": 50})
    assert release.apply(app, "promote") == "promote 1.0.1 (was 1.0.0)"
    assert state(app) == ("1.0.1", "1.0.1", release.NO_CANARY)


def test_abort_restores_image_and_chart():
    app = application(canary="1.0.1", weight=10)
    release.apply(app, "abort")
    assert state(app) == ("1.0.0", "1.0.0", release.NO_CANARY)


@pytest.mark.parametrize("command", [
    ("canary", "1.0.2", "10"),
    ("canary", "1.0.1", "101"),
    ("canary", "1.0.0", "10"),
    ("unknown",),
])
def test_invalid_steps_change_nothing(command):
    app = application(canary="1.0.1", weight=10)
    with pytest.raises(release.ReleaseError):
        release.apply(app, *command)
    assert app == application(canary="1.0.1", weight=10)


def test_promote_and_abort_need_a_canary():
    for action in ("promote", "abort"):
        with pytest.raises(release.ReleaseError):
            release.apply(application(), action)


@pytest.fixture
def artifactory():
    """A stand-in for JFrog. "digests" maps repository to digest; promoting copies unless told otherwise."""
    class Handler(BaseHTTPRequestHandler):
        digests, calls, result = {"dev": "sha256:aaa"}, [], None

        def do_HEAD(self):
            digest = self.digests.get(self.path.split("/")[4])
            self.send_response(200 if digest else 404)
            self.send_header("Docker-Content-Digest", digest or "")
            self.end_headers()

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.calls.append((self.path, body, self.headers["Authorization"]))
            self.digests[body["targetRepo"]] = self.result or self.digests["dev"]
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield jfrog.Artifactory(f"http://127.0.0.1:{server.server_port}/artifactory", "token"), Handler
    server.shutdown()


def test_jfrog_promotion_copies_and_checks_the_digest(artifactory):
    server, handler = artifactory
    assert server.promote("alfandega", "1.0.1", "dev", "prod") == "sha256:aaa"
    path, body, authorization = handler.calls[0]
    assert path == "/artifactory/api/docker/dev/v2/promote"
    assert body == {"targetRepo": "prod", "dockerRepository": "alfandega", "tag": "1.0.1", "copy": True}
    assert authorization == "Bearer token"


def test_jfrog_promotion_fails_when_the_digest_changes(artifactory):
    server, handler = artifactory
    handler.result = "sha256:bbb"
    with pytest.raises(SystemExit, match="sha256:aaa was tested"):
        server.promote("alfandega", "1.0.1", "dev", "prod")


def test_jfrog_refuses_plain_http():
    with pytest.raises(SystemExit):
        jfrog.Artifactory("http://jfrog.example", "token")
