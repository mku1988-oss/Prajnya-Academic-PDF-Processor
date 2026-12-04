"""
How Prajnya connects to llama-server (eval/connection_fix/GATE.md).

Three real problems are pinned here:
  - `localhost` costs about 2 s a connection on Windows, so it becomes 127.0.0.1;
  - llama-server's router can close a connection it offered to keep, losing the
    next request, so each local request uses a new connection, and a crop read
    that got no answer is asked once more;
  - an unload answers before the model has gone, and a load sent too early is
    refused, so we wait for the model to go and read every answer.
"""
import logging
import select
import socket
import threading

import pytest
import requests
from PIL import Image

from src.llm.providers.backends import local as local_module
from src.llm.providers.backends.local import LocalOpenAIBackend
from src.llm.providers.local_address import prefer_ipv4_loopback
from src.llm.providers.schemas import ModelProfile, UniversalConfig
from src.processing import run_provenance
from src.processing.utils import model_swap
from src.processing.utils.model_swap import RouterClient

QUIET = logging.getLogger("test_server_connection")
ANSWER = {"choices": [{"message": {"content": "text"}, "finish_reason": "stop"}]}


# ---------------------------------------------------------------------------
# T1: the address
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("url, expected", [
    ("http://localhost:9931", "http://127.0.0.1:9931"),
    ("http://LocalHost:9931/v1/chat/completions?a=1#x",
     "http://127.0.0.1:9931/v1/chat/completions?a=1#x"),
    ("https://localhost/health", "https://127.0.0.1/health"),
    ("http://user:p%40ss@localhost:8080/v1", "http://user:p%40ss@127.0.0.1:8080/v1"),
])
def test_localhost_becomes_ipv4_and_everything_else_is_kept(url, expected):
    assert prefer_ipv4_loopback(url) == expected


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:9931/v1", "http://[::1]:9931/v1", "http://192.168.1.20:9931",
    "http://my-server:9931", "http://localhost.example.org/v1", "http://notlocalhost:1",
    "https://openrouter.ai/api/v1/chat/completions", "http://example.org/localhost",
])
def test_every_other_address_is_untouched(url):
    assert prefer_ipv4_loopback(url) == url


def test_the_router_client_uses_the_ipv4_address():
    assert RouterClient("http://localhost:9931/").base_url == "http://127.0.0.1:9931"
    assert RouterClient("http://[::1]:9931").base_url == "http://[::1]:9931"


def test_the_provenance_probe_uses_the_ipv4_address(monkeypatch):
    asked = []

    def refuse(url, timeout):
        asked.append(url)
        raise OSError("down")

    monkeypatch.setattr(run_provenance.urllib.request, "urlopen", refuse)
    strategy = {"vlm_provider": {"local_server": {"enabled": True, "host": "localhost",
                                                  "port": 9931}}}
    with pytest.raises(OSError):
        run_provenance.llama_server_record(strategy)
    assert asked == ["http://127.0.0.1:9931/props"]


# ---------------------------------------------------------------------------
# T2 and T3: what the backend sends, and the one retry
# ---------------------------------------------------------------------------

class ScriptedSession:
    """Answers each POST with the next scripted reply (an exception is raised)."""

    def __init__(self, *replies):
        self.replies, self.sent, self.health = list(replies), [], []

    def post(self, url, headers=None, json=None, timeout=None):
        self.sent.append((url, headers))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def get(self, url, headers=None, timeout=None):
        self.health.append((url, headers))
        return Reply(200, {})


class Reply:
    def __init__(self, status_code, body, text=""):
        self.status_code, self.body, self.text = status_code, body, text

    def json(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)


class ReadTimeoutError(Exception):
    """Named like urllib3's, which requests can wrap in a ConnectionError."""


def backend(session, cloud=False, **config):
    profile = ModelProfile(model_name="reader",
                           model_type="cloud_api_openai" if cloud else "local")
    return LocalOpenAIBackend(profile, UniversalConfig(**config), session=session,
                              cloud=cloud, api_key="k" if cloud else None, logger=QUIET)


def crop():
    return Image.new("RGB", (8, 8), "white")


def test_a_local_request_uses_the_ipv4_address_and_a_new_connection():
    session = ScriptedSession(Reply(200, ANSWER))
    made = backend(session)
    made.read_crop(crop(), "p")
    made.check_availability()
    assert session.sent[0][0] == "http://127.0.0.1:9931/v1/chat/completions"
    assert session.sent[0][1]["Connection"] == "close"
    assert session.health == [("http://127.0.0.1:9931/health", {"Connection": "close"})]


def test_the_configured_endpoint_itself_is_not_changed():
    """The config, and so the run's config_sha256, stays as the user wrote it."""
    made = backend(ScriptedSession(Reply(200, ANSWER)))
    made.read_crop(crop(), "p")
    assert made.config.api_endpoint == "http://localhost:9931/v1/chat/completions"


def test_a_cloud_request_is_unchanged():
    session = ScriptedSession(Reply(200, ANSWER), requests.ConnectionError("lost"))
    made = backend(session, cloud=True, api_endpoint="https://cloud.example/v1/chat")
    made.read_crop(crop(), "p")
    made.check_availability()
    assert session.sent[0][0] == "https://cloud.example/v1/chat"
    assert "Connection" not in session.sent[0][1]
    assert "Connection" not in session.health[0][1]
    assert made.read_crop(crop(), "p") == ""        # a lost cloud request is not repeated
    assert len(session.sent) == 2


def test_a_crop_read_with_no_answer_is_asked_once_more(caplog):
    session = ScriptedSession(requests.ConnectionError("closed"), Reply(200, ANSWER))
    with caplog.at_level(logging.WARNING, logger=QUIET.name):
        assert backend(session).read_crop(crop(), "p") == "text"
    assert len(session.sent) == 2
    assert [r.levelname for r in caplog.records] == ["WARNING"]


def test_two_lost_crop_reads_give_an_empty_string():
    session = ScriptedSession(requests.ConnectionError("1"), requests.ConnectionError("2"))
    assert backend(session).read_crop(crop(), "p") == ""
    assert len(session.sent) == 2


@pytest.mark.parametrize("reply", [
    requests.ReadTimeout("slow"),
    requests.ConnectTimeout("slow"),                        # also a ConnectionError
    requests.ConnectionError(ReadTimeoutError("slow body")),
    Reply(500, {}),
    Reply(200, ValueError("not JSON")),
    Reply(200, {"choices": []}),
])
def test_no_other_failed_crop_read_is_repeated(reply):
    session = ScriptedSession(reply, Reply(200, ANSWER))
    assert backend(session).read_crop(crop(), "p") == ""
    assert len(session.sent) == 1


def test_urllib3_still_uses_the_name_we_check_for():
    """`_is_timeout` goes by this class name; this fails if urllib3 renames it."""
    from urllib3.exceptions import ReadTimeoutError as real
    assert real.__name__ == "ReadTimeoutError"
    assert local_module._is_timeout(requests.ConnectionError(real(None, "/", "slow")))


# ---------------------------------------------------------------------------
# T4: the real failure, with a real server
# ---------------------------------------------------------------------------

class PromisingServer:
    """
    Says it will keep each connection open, then never answers a second
    request on it, as llama.cpp #29680 describes. It waits for that request
    before closing, so reusing a connection always loses it.

    Asked for "Connection: close", it answers "Connection: close" and closes,
    as b12035 does (cpp-httplib) and HTTP requires. Python stops reusing a
    connection because of that ANSWER, not because of what it sent, so the
    fix would not work with a server that ignores the request.
    """

    BODY = (b'{"choices":[{"message":{"content":"text"},"finish_reason":"stop"}]}')

    def __enter__(self):
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()
        return self

    def __exit__(self, *_exc):
        self.listener.close()

    def _accept(self):
        while True:
            try:
                connection, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection):
        with connection:
            try:
                head = self._read_request(connection)
                close = b"connection: close" in head.lower()
                offer = b"Connection: close" if close else b"Keep-Alive: timeout=5, max=100"
                connection.sendall(
                    b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n%s\r\n"
                    b"Content-Length: %d\r\n\r\n%s" % (offer, len(self.BODY), self.BODY))
                if not close:
                    select.select([connection], [], [], 5)  # a second request, or the close
            except OSError:
                pass

    @staticmethod
    def _read_request(connection):
        data = b""
        while b"\r\n\r\n" not in data:
            data += connection.recv(65536)
        head, _, body = data.partition(b"\r\n\r\n")
        lengths = [int(line.split(b":")[1]) for line in head.lower().split(b"\r\n")
                   if line.startswith(b"content-length:")]
        while len(body) < (lengths[0] if lengths else 0):
            body += connection.recv(65536)
        return head


def test_reusing_a_connection_loses_requests_and_the_backend_does_not():
    with PromisingServer() as server:
        url = f"http://localhost:{server.port}/v1/chat/completions"
        reused, lost = requests.Session(), 0
        for _ in range(20):                                 # how the backend used to send
            try:
                reused.post(prefer_ipv4_loopback(url), json={"n": 1}, timeout=10)
            except requests.ConnectionError:
                lost += 1
        assert lost > 0, "the test server did not reproduce the failure"

        made = backend(requests.Session(), api_endpoint=url)
        answers = [made._post({"n": n}) for n in range(600)]    # _post never retries
        assert all(answer == ANSWER for answer in answers)


# ---------------------------------------------------------------------------
# Points 4 and 5: waiting for a model to go, and reading the answers
# ---------------------------------------------------------------------------

class FakeRouter:
    """
    Behaves like llama-server's router with `--models-max 1` (b12035's code):
    unload answers at once, the model counts as running for `exit_after`
    seconds more, and a load sent in that time is refused. Time is simulated.
    """

    def __init__(self, loaded=None, exit_after=0.5, load_takes=1.0):
        self.now, self.exit_after, self.load_takes = 0.0, exit_after, load_takes
        self.running = {loaded: "loaded"} if loaded else {}
        self.gone_at, self.ready_at, self.posts = {}, {}, []
        self.status_fails, self.load_fails, self.scripted = False, False, {}

    # -- what RouterClient calls ------------------------------------------
    def get(self, url, timeout):
        self._update()
        if self.status_fails:
            raise requests.ConnectionError("down")
        names = {"a", "b"} | set(self.running)
        return Reply(200, {"data": [
            {"id": n, "status": {"value": self.running.get(n, "unloaded")}} for n in names]})

    def post(self, url, json, timeout):
        self._update()
        action, model = url.rsplit("/", 1)[1], json["model"]
        self.posts.append((action, model, round(self.now, 2)))
        if self.scripted.get(action):
            return error_reply(*self.scripted[action].pop(0))
        if action == "unload":
            if model not in self.running:
                return error_reply(400, "model is not running")
            self.gone_at[model] = self.now + self.exit_after
            return Reply(200, {"success": True})
        if self.running:
            return error_reply(500, "model limit reached, try again later")
        self.running[model] = "loading"
        self.ready_at[model] = self.now + self.load_takes
        return Reply(200, {"success": True})

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    # -- helpers ------------------------------------------------------------
    def _update(self):
        for model, when in list(self.gone_at.items()):
            if self.now >= when:
                self.running.pop(model, None)
                del self.gone_at[model]
        for model, when in list(self.ready_at.items()):
            if self.now >= when:
                del self.ready_at[model]
                if self.load_fails:
                    self.running.pop(model)
                else:
                    self.running[model] = "loaded"

    def sent(self, action):
        return [post for post in self.posts if post[0] == action]


def error_reply(status, message):
    return Reply(status, {"error": {"code": status, "message": message}}, text=message)


@pytest.fixture
def make_client(monkeypatch):
    def make(**options):
        router = FakeRouter(**options)
        monkeypatch.setattr(model_swap.requests, "get", router.get)
        monkeypatch.setattr(model_swap.requests, "post", router.post)
        monkeypatch.setattr(model_swap, "time", router)
        return router, RouterClient("http://localhost:9931", logger=QUIET)
    return make


def test_a_swap_waits_for_the_old_model_to_go(make_client):
    router, client = make_client(loaded="a", exit_after=1.5)
    assert client.set_resident(["b"]) is True
    assert router.running == {"b": "loaded"}
    assert len(router.sent("load")) == 1                # sent once, never refused
    assert router.sent("load")[0][2] >= 1.5


def test_a_model_that_never_goes_stops_the_swap(make_client, caplog):
    router, client = make_client(loaded="a", exit_after=10_000)
    with caplog.at_level(logging.ERROR, logger=QUIET.name):
        assert client.set_resident(["b"]) is False
    assert router.sent("load") == []                    # nothing joins it on the GPU
    assert 60 <= router.now < 62
    assert "nothing was loaded" in caplog.text


def test_an_unknown_status_is_not_proof_that_the_model_has_gone(make_client):
    router, client = make_client(loaded="a")
    router.status_fails = True
    assert client.unload("a") is False                  # could not even be checked
    assert client._wait_until_gone("a", timeout=2) is False
    assert client.loaded_models() == set()              # unchanged for its other callers


def test_sleeping_and_loading_models_still_count_as_running(make_client):
    router, client = make_client()
    for state in ("loading", "sleeping", "some-new-state"):
        router.running = {"a": state}
        assert client._is_active("a") is True
    router.running = {}
    assert client._is_active("a") is False
    assert client._is_active("a name the router does not list") is False


def test_a_limit_refusal_is_retried_briefly(make_client, caplog):
    router, client = make_client()
    router.scripted["load"] = [(500, "model limit reached, try again later")] * 2
    with caplog.at_level(logging.WARNING, logger=QUIET.name):
        assert client.load("b") is True
    assert len(router.sent("load")) == 3
    assert caplog.text.count("asking again") == 2


def test_a_limit_refusal_that_lasts_gives_up_after_ten_seconds(make_client):
    router, client = make_client()
    router.scripted["load"] = [(500, "model limit reached, try again later")] * 1000
    assert client.load("b") is False
    assert 10 <= router.now < 11                        # it used to wait 180 s


@pytest.mark.parametrize("status, message", [
    (500, "failed to spawn the process"), (404, "model is not found"),
    (400, "model is already running"),                  # but it is not listed as running
])
def test_any_other_load_refusal_fails_at_once_with_the_servers_message(
        make_client, caplog, status, message):
    router, client = make_client()
    router.scripted["load"] = [(status, message)]
    with caplog.at_level(logging.ERROR, logger=QUIET.name):
        assert client.load("b") is False
    assert router.now == 0 and len(router.sent("load")) == 1
    assert message in caplog.text


def test_already_running_is_fine_when_the_model_really_is_loading(make_client):
    router, client = make_client()
    router.running, router.ready_at = {"b": "loading"}, {"b": 2.0}
    router.scripted["load"] = [(400, "model is already running")]
    assert client.load("b") is True
    assert router.now >= 2.0


def test_a_load_that_dies_is_not_waited_for(make_client, caplog):
    router, client = make_client(load_takes=3.0)
    router.load_fails = True
    with caplog.at_level(logging.ERROR, logger=QUIET.name):
        assert client.load("b") is False
    assert router.now < 4
    assert "stopped while loading" in caplog.text


def test_a_load_that_never_finishes_still_times_out(make_client):
    router, client = make_client(load_takes=10_000)
    assert client.load("b", timeout=20) is False
    assert 20 <= router.now < 21


def test_a_refused_unload_is_a_failure_unless_the_model_has_gone(make_client):
    router, client = make_client(loaded="a")
    router.scripted["unload"] = [(500, "cannot stop it")]
    assert client.unload("a") is False

    router.scripted["unload"] = [(400, "model is not running")]
    assert client.unload("a") is False                  # still listed as loaded

    stops_itself = router.post

    def post(url, json, timeout):
        router.running.clear()
        return stops_itself(url, json, timeout)

    model_swap.requests.post = post                     # undone by the fixture
    assert client.unload("a") is True


def test_with_room_for_two_models_the_old_one_still_goes_first(make_client):
    """The default `--models-max` is 4: the server would happily keep both."""
    router, client = make_client(loaded="a")
    order = []
    original = router.post

    def post(url, json, timeout):
        order.append((url.rsplit("/", 1)[1], dict(router.running)))
        return original(url, json, timeout)

    model_swap.requests.post = post
    assert client.set_resident(["b"]) is True
    assert order[0][0] == "unload"
    assert order[1] == ("load", {})                     # the GPU was empty


def test_a_plain_single_model_server_is_never_waited_for(make_client, monkeypatch):
    """A server without router mode reports no status at all."""
    router, client = make_client()
    monkeypatch.setattr(model_swap.requests, "get", lambda url, timeout: Reply(
        200, {"data": [{"id": "a"}]}))
    assert client.unload("a") is True
    assert router.posts == []


@pytest.mark.parametrize("body, text, expected", [
    ({"error": {"message": "why"}}, "", "why"), ({"error": "why"}, "", "why"),
    (ValueError("no JSON"), "plain why", "plain why"), (["a list"], "plain why", "plain why"),
    ({}, "plain why", "plain why"),
])
def test_the_servers_message_is_found_in_any_form(body, text, expected):
    assert model_swap._error_message(Reply(500, body, text=text)) == expected
