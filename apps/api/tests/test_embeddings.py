import math

import pytest

from antibocor.compiler.fixtures import OBJECTIVES
from antibocor.embeddings import OnnxBgeM3, OllamaBgeM3, provider, validate_vectors
from antibocor.studio import ollama
from antibocor.studio import retrieval
from antibocor.studio.sources import DEFAULT_SOURCE


def test_vectors_validate_shape_finiteness_and_normalize():
    vector = validate_vectors([[3.0, 4.0]], 1, 2)[0]
    assert vector == pytest.approx([0.6, 0.8])
    for bad in ([[0.0, 0.0]], [[math.nan, 1.0]], [[1.0]], []):
        with pytest.raises(ValueError):
            validate_vectors(bad, 1, 2)


def test_missing_model_does_not_load_or_download(tmp_path):
    embedding = OnnxBgeM3(tmp_path)
    assert not embedding.available()
    assert not list(tmp_path.iterdir())


def test_missing_provider_keeps_explicit_mapping_but_abstains_without_one(monkeypatch):
    class Missing:
        def available(self):
            return False
    monkeypatch.setattr(retrieval, 'provider', Missing)
    mapped = retrieval.retrieve(DEFAULT_SOURCE, OBJECTIVES[1])
    assert mapped.mapped and not mapped.abstained and mapped.mode == 'lexical'
    assert mapped.chunks[0].semantic is None and 'unavailable' in mapped.reason
    unmapped = DEFAULT_SOURCE.model_copy(update={'chunks': [c.model_copy(update={'objective_id': None}) for c in DEFAULT_SOURCE.chunks]})
    absent = retrieval.retrieve(unmapped, OBJECTIVES[1])
    assert absent.abstained and not absent.chunks and absent.best_semantic is None


def test_uncalibrated_provider_never_infers_unmapped_coverage(monkeypatch):
    class Uncalibrated:
        fingerprint = "uncalibrated"
        def available(self):
            return True
        def encode(self, texts):
            pytest.fail('Unmapped uncalibrated vectors must not be used to infer coverage')
    monkeypatch.setattr(retrieval, 'provider', Uncalibrated)
    source = DEFAULT_SOURCE.model_copy(update={'chunks': [c.model_copy(update={'objective_id': None}) for c in DEFAULT_SOURCE.chunks]})
    result = retrieval.retrieve(source, OBJECTIVES[1])
    assert result.abstained and 'not been calibrated' in result.reason


def test_default_provider_is_ollama_and_onnx_is_explicit(monkeypatch):
    monkeypatch.delenv("EMBEDDING_PROVIDER", raising=False)
    assert isinstance(provider(), OllamaBgeM3)
    monkeypatch.setenv("EMBEDDING_PROVIDER", "onnx")
    assert isinstance(provider(), OnnxBgeM3)


def test_unrecognized_ollama_weights_do_not_infer_coverage(monkeypatch):
    monkeypatch.setenv("EMBEDDING_PROVIDER", "ollama")
    monkeypatch.setenv("EMBEDDING_MODEL", "bge-m3")
    monkeypatch.setattr(ollama, "model_digest", lambda model: "sha256:" + "b" * 64)
    monkeypatch.setattr(ollama, "embed", lambda *args: pytest.fail("Uncalibrated weights must not infer coverage"))
    source = DEFAULT_SOURCE.model_copy(update={"chunks": [c.model_copy(update={"objective_id": None}) for c in DEFAULT_SOURCE.chunks]})
    result = retrieval.retrieve(source, OBJECTIVES[1])
    assert result.abstained and "not been calibrated" in result.reason


def test_changed_model_does_not_write_vectors_under_previous_fingerprint(monkeypatch):
    class Replaced:
        calls = 0
        @property
        def fingerprint(self):
            self.calls += 1
            return "first" if self.calls == 1 else "second"
        def encode(self, texts):
            return [[1.0] for _ in texts]
    monkeypatch.setattr(retrieval.chunk_vectors, "missing", lambda key, keys: set(keys))
    monkeypatch.setattr(retrieval.chunk_vectors, "add", lambda *args: pytest.fail("Changed weights must not be cached"))
    with pytest.raises(ValueError, match="changed"):
        retrieval.embed_candidates([DEFAULT_SOURCE.chunks[0]], "query", Replaced())


def test_download_resumes_after_interruption(monkeypatch, tmp_path):
    import hashlib
    import httpx
    from antibocor.embeddings import provision

    data = b"x" * (1024 * 1024) + b"model-weights"
    offset = 1024 * 1024
    requests = []

    class Interrupted(httpx.SyncByteStream):
        def __iter__(self):
            yield data[:offset]
            raise httpx.ReadTimeout("interrupted")

    def respond(request):
        requests.append(request.headers.get("range"))
        if len(requests) == 1:
            return httpx.Response(200, stream=Interrupted())
        return httpx.Response(206, headers={"Content-Range": f"bytes {offset}-{len(data)-1}/{len(data)}"}, content=data[offset:])

    client = httpx.Client(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(provision.httpx, "Client", lambda **kwargs: client)
    monkeypatch.setattr(provision, "model_dir", lambda: tmp_path)
    monkeypatch.setattr(provision, "FILES", {"model.onnx": (len(data), hashlib.sha256(data).hexdigest())})
    monkeypatch.setattr(provision.time, "sleep", lambda _: None)
    provision.main()
    assert requests == [None, f"bytes={offset}-"]
    assert (tmp_path / "model.onnx").read_bytes() == data
