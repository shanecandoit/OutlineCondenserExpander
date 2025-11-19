import re

from provider import Provider


SAMPLE = "This is sentence one. This is sentence two. This is sentence three."


def test_condense_reduces_sentences():
    p = Provider(config={})
    res = p.transform(SAMPLE, mode="condense", ratio=0.5)
    assert res
    # result should contain at least one of the original sentence starts
    assert "This is" in res
    # count sentences in result (rough)
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", res) if s.strip()]
    assert len(sentences) <= 2


def test_reconstruct_adds_detail():
    p = Provider(config={})
    res = p.transform("Short outline.", mode="reconstruct", ratio=2.0)
    assert res
    assert "(Reconstructed detail.)" in res


def test_call_model_includes_outline():
    p = Provider(config={})
    res = p.call_model("Please continue.", outline="Bullet 1\nBullet 2")
    assert res
    # call_model builds a combined prompt; fallback returns reconstructed detail
    assert "(Reconstructed detail.)" in res or "Outline so far" in res
