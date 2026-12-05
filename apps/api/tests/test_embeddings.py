import math

import pytest

from antibocor.compiler.fixtures import OBJECTIVES
from antibocor.embeddings import OnnxBgeM3, validate_vectors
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
        def available(self):
            return True
        def encode(self, texts):
            pytest.fail('Unmapped uncalibrated vectors must not be used to infer coverage')
    monkeypatch.setattr(retrieval, 'provider', Uncalibrated)
    source = DEFAULT_SOURCE.model_copy(update={'chunks': [c.model_copy(update={'objective_id': None}) for c in DEFAULT_SOURCE.chunks]})
    result = retrieval.retrieve(source, OBJECTIVES[1])
    assert result.abstained and 'not been calibrated' in result.reason
