"""
RouterClient — drive which model(s) the llama-server router keeps resident in VRAM.

For biology researchers: our offline engine may run several vision models (one to read pages, one
to locate tables, one to describe figures), but a limited-VRAM GPU cannot hold all of them at
once. The models live behind one llama-server running in "router" mode: you ask it to load or
unload a model by name, and it juggles GPU memory for you.

This module is the small, explicit remote control the pipeline uses to say "for this phase, keep
exactly these models resident." Which model names correspond to which role is decided entirely by
config (the strategy's profile_registry) and passed in as arguments — this module never names a
model itself. It exists because three facts make the naive approach unsafe:

  1. Some models are small enough to be co-resident (the reader + the table locator fit together),
     while a larger model may fit with NOTHING else. Loading such a model while others are resident
     would exceed the card, so before switching phases we must explicitly UNLOAD what we no longer
     need rather than trust the router's automatic eviction (it counts models, not memory).
  2. `POST /models/load` returns as soon as the request is ACCEPTED, not when the weights are on
     the GPU. Timing that call reports a fraction of a second and is wrong. We must POLL
     `/v1/models` until the model reports status "loaded" before sending it any work.
  3. `POST /models/unload` also returns at once, while the model is still shutting down (0.4-1.5 s
     measured). Until its process has exited, the router counts it as running, and a load sent in
     that time is refused: "model limit reached, try again later". So we POLL until the model is
     gone before loading the next one, and we read every answer's status: a refused load must
     never be waited for (eval/connection_fix/RESULTS_STAGE0.md).

The server is launched and owned OUTSIDE this process (the user starts it). This client only talks
to its HTTP API; it never spawns or kills the server.
"""

import logging
import time
from typing import Dict, List, Optional, Set

import requests

from ...llm.providers.local_address import prefer_ipv4_loopback
from .. import operations


# The router reports each model's readiness under status.value; "loaded" means weights resident.
LOADED_STATE = "loaded"
LOADING_STATE = "loading"
UNLOADED_STATE = "unloaded"

# Poll cadence while waiting for a model to finish loading (cold loads take 1-12 s). A status
# check takes a few milliseconds, so this adds almost no load to the server.
POLL_INTERVAL_SECONDS = 0.25

# Poll cadence while waiting for a model to leave the GPU (about half a second in most swaps).
UNLOAD_POLL_SECONDS = 0.1

# A load refused because the router is still freeing a place is asked again, for at most this
# long. A safety net: waiting for the unload should already prevent the refusal.
LIMIT_RETRY_SECONDS = 10.0
LIMIT_RETRY_INTERVAL_SECONDS = 0.25

# The router's own words (llama.cpp tools/server/server-models.cpp), compared in lower case.
LIMIT_REACHED = "model limit reached"
ALREADY_RUNNING = "already running"
NOT_RUNNING = "not running"


class RouterClient:
    """
    A thin, poll-correct client for the llama-server model-management API.

    Usage (model names come from the caller's config, shown here as placeholders):
        router = RouterClient("http://localhost:9931")
        router.set_resident([reader_model, layout_model])   # Phase A: co-resident readers
        ... run extraction + layout calls ...
        router.set_resident([understanding_model])          # Phase B: one swap, exclusive
    """

    def __init__(self, base_url: str, logger: Optional[logging.Logger] = None):
        """
        Args:
            base_url: root URL of the running router, e.g. "http://localhost:9931" (no trailing
                path). The /models and /v1/models endpoints hang off this. `localhost` is
                reached through 127.0.0.1 (see `prefer_ipv4_loopback`).
            logger: optional logger; a module logger is used if omitted.
        """
        self.base_url = prefer_ipv4_loopback(base_url.rstrip("/"))
        self.logger = logger or logging.getLogger("RouterClient")

    # -- introspection --------------------------------------------------------------------

    def model_states(self) -> Optional[Dict[str, Optional[str]]]:
        """
        Every model's status as the router reports it: {model id: "loaded", "unloaded", ...}.

        Returns:
            None when the router could not be asked. That is NOT the same as an empty answer: it
            says nothing about what is on the GPU, so it never counts as "the model is gone".
            A model with no status (plainer, single-model builds) maps to None.
        """
        try:
            response = requests.get(f"{self.base_url}/v1/models", timeout=10)
            response.raise_for_status()
            entries = response.json().get("data", [])
        except (requests.RequestException, ValueError) as error:
            self.logger.warning(f"Could not list router models: {error}")
            return None

        states = {}
        for entry in entries:
            status = entry.get("status")
            # status may be {"value": "loaded"} on the router, or absent on plainer builds.
            states[entry.get("id")] = status.get("value") if isinstance(status, dict) else status
        return states

    def loaded_models(self) -> Set[str]:
        """
        The set of model names currently reporting status "loaded".

        Returns:
            Model ids the router says are resident right now. Empty set if the server cannot be
            reached or returns nothing (callers treat that as "nothing resident").
        """
        states = self.model_states() or {}
        return {model for model, state in states.items() if state == LOADED_STATE}

    # -- primitives -----------------------------------------------------------------------

    def load(self, model: str, timeout: int = 180) -> bool:
        """
        Load `model` and wait until it is truly resident.

        Args:
            model: model id as defined in model.ini (e.g. "glm-ocr").
            timeout: seconds to wait for the weights to reach "loaded".

        Returns:
            True once the model is resident; False as soon as the server refuses the load, the
            load fails, or the time runs out.
        """
        if model in self.loaded_models():
            self.logger.debug(f"Model '{model}' already resident")
            return True

        self.logger.info(f"Loading model '{model}' ...")
        start = time.monotonic()
        if not self._request_load(model, timeout):
            return False
        if not self._wait_until_loaded(model, timeout):
            return False
        seconds = time.monotonic() - start
        self.logger.info(f"Model '{model}' resident in {seconds:.1f}s")
        operations.current().call("model_load", model, seconds)
        return True

    def unload(self, model: str, timeout: int = 60) -> bool:
        """
        Unload `model` and wait until it has really gone, freeing its VRAM.

        A model the router does not list as loaded is a no-op success.

        Args:
            model: model id as defined in model.ini.
            timeout: seconds to wait for the model to leave the GPU.

        Returns:
            True once the router no longer counts the model as running. False if the router
            cannot be asked, refuses, or the model never goes. After a False, do NOT load
            another model: two may not fit on the GPU together.
        """
        states = self.model_states()
        if states is None:
            self.logger.error(f"Cannot unload '{model}': the router's status is unknown")
            return False
        if states.get(model) != LOADED_STATE:
            return True

        self.logger.info(f"Unloading model '{model}' ...")
        with operations.current().timed_call("model_unload", model):
            return self._unload(model, timeout)

    def _unload(self, model: str, timeout: int) -> bool:
        """The unload request and the wait (timed by `unload`)."""
        try:
            response = requests.post(f"{self.base_url}/models/unload", json={"model": model},
                                     timeout=timeout)
        except requests.RequestException as error:
            self.logger.error(f"Unload request for '{model}' failed: {error}")
            return False

        if response.status_code >= 400:
            message = _error_message(response)
            # It may have stopped by itself between our check and the request.
            if NOT_RUNNING not in message.lower() or self._is_active(model):
                self.logger.error(f"The server refused to unload '{model}' "
                                  f"(HTTP {response.status_code}): {message}")
                return False
            return True
        return self._wait_until_gone(model, timeout)

    # -- the workhorse --------------------------------------------------------------------

    def set_resident(self, models: List[str], timeout: int = 180) -> bool:
        """
        Make the resident set EXACTLY `models`: unload anything else, then load each of these.

        This is the one call each phase uses. Unloading first is load-bearing, not tidiness — it
        is what frees the VRAM the incoming models need (OlmOCR cannot fit beside GLM+DeepSeek).
        If a model cannot be unloaded, NOTHING is loaded.

        Args:
            models: the model ids that should be resident after this call (and only these).
            timeout: per-model load timeout.

        Returns:
            True only if every requested model ended up resident.
        """
        wanted = set(models)

        # 1. Evict every resident model the next phase does not need, and wait until it is gone.
        for resident in sorted(self.loaded_models() - wanted):
            if not self.unload(resident):
                self.logger.error(f"'{resident}' is still on the GPU, so nothing was loaded "
                                  f"(wanted {sorted(wanted)})")
                return False

        # 2. Load each wanted model, polling until the weights are actually on the GPU.
        all_ok = True
        for model in models:
            if not self.load(model, timeout=timeout):
                all_ok = False

        self.logger.info(f"Resident models now: {sorted(self.loaded_models())} (wanted {sorted(wanted)})")
        return all_ok

    # -- helpers (after the main methods, per CLAUDE.md) ----------------------------------

    def _request_load(self, model: str, timeout: int) -> bool:
        """
        Ask the server to load `model`; True when it accepted (or is already loading it).

        "Model limit reached, try again later" means the router has not freed a place yet, so it
        is asked again for a short while. Any other refusal fails at once, with the server's
        own message.
        """
        give_up = time.monotonic() + min(LIMIT_RETRY_SECONDS, timeout)
        while True:
            try:
                response = requests.post(f"{self.base_url}/models/load", json={"model": model},
                                         timeout=timeout)
            except requests.RequestException as error:
                self.logger.error(f"Load request for '{model}' failed: {error}")
                return False
            if response.status_code < 400:
                return True

            message = _error_message(response)
            if ALREADY_RUNNING in message.lower():
                state = (self.model_states() or {}).get(model)
                if state in (LOADED_STATE, LOADING_STATE):
                    return True
            elif LIMIT_REACHED in message.lower() and time.monotonic() < give_up:
                self.logger.warning(f"The server has no free place for '{model}' yet "
                                    f"({message}); asking again")
                time.sleep(LIMIT_RETRY_INTERVAL_SECONDS)
                continue
            self.logger.error(f"The server refused to load '{model}' "
                              f"(HTTP {response.status_code}): {message}")
            return False

    def _wait_until_loaded(self, model: str, timeout: int) -> bool:
        """
        Block until `model` reports "loaded", its load fails, or `timeout` seconds elapse.

        This is the step that makes loads correct: /models/load returns an async acknowledgement,
        so only the /v1/models status tells us the weights are actually resident. A model that
        was "loading" and is now "unloaded" has failed, and waiting longer would not help.
        """
        deadline = time.monotonic() + timeout
        was_loading = False
        while time.monotonic() < deadline:
            state = (self.model_states() or {}).get(model)
            if state == LOADED_STATE:
                return True
            if state == LOADING_STATE:
                was_loading = True
            elif state == UNLOADED_STATE and was_loading:
                self.logger.error(f"Model '{model}' stopped while loading (see the server's log)")
                return False
            time.sleep(POLL_INTERVAL_SECONDS)
        self.logger.error(f"Model '{model}' never reached '{LOADED_STATE}' within {timeout}s")
        return False

    def _wait_until_gone(self, model: str, timeout: int) -> bool:
        """
        Block until the router no longer counts `model` as running, or `timeout` seconds elapse.

        The router changes the status to "unloaded" only after the model's process has exited.
        """
        deadline = time.monotonic() + timeout
        while True:
            if not self._is_active(model):
                return True
            if time.monotonic() >= deadline:
                self.logger.error(f"Model '{model}' was still running {timeout}s after the "
                                  f"unload request")
                return False
            time.sleep(UNLOAD_POLL_SECONDS)

    def _is_active(self, model: str) -> bool:
        """Might `model` still be running? True when the router cannot be asked."""
        states = self.model_states()
        if states is None:
            return True
        return states.get(model) not in (None, UNLOADED_STATE)


def _error_message(response) -> str:
    """The server's own error text: {"error": {"message": ...}}, or the plain body."""
    try:
        error = response.json().get("error")
    except (ValueError, AttributeError):
        return str(response.text)[:200]
    if isinstance(error, dict):
        error = error.get("message")
    return str(error or response.text)[:200]
