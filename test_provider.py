import os
import re
import yaml
import pytest

from provider import Provider, extract_text


SAMPLE = "This is sentence one. This is sentence two. This is sentence three."


# integration test
def test_lmstudio_connectivity():
    """Test basic connectivity to LM Studio.
    
    This test loads config.yaml and attempts to send a simple prompt to LM Studio.
    If config.yaml doesn't exist or LM Studio is not configured, the test is skipped.
    """
    if not os.environ.get("RUN_LMSTUDIO_TESTS"):
        pytest.skip("Integration tests disabled")

    config_path = os.path.join(os.path.dirname(__file__), "config.yaml")
    
    # Skip if config.yaml doesn't exist
    if not os.path.exists(config_path):
        pytest.skip("config.yaml not found - skipping LM Studio connectivity test")
    
    # Load config
    with open(config_path, "r") as f:
        config = yaml.safe_load(f)
    
    # Skip if LM Studio is not configured
    if not config or config.get("provider") != "lmstudio":
        pytest.skip("LM Studio not configured in config.yaml - skipping connectivity test")
    
    # Check if endpoint is configured
    lmstudio_config = config.get("lmstudio", {})
    endpoint = lmstudio_config.get("endpoint")
    if not endpoint:
        pytest.skip("LM Studio endpoint not configured - skipping connectivity test")
    
    print(f"\n[TEST] Testing LM Studio connectivity to: {endpoint}")
    print(f"[TEST] Model: {lmstudio_config.get('model', 'not specified')}")
    
    # Create provider with the loaded config
    p = Provider(config=config)
    
    # Send a simple test prompt
    test_prompt = "Say 'hello' and nothing else."
    print(f"[TEST] Sending test prompt: {test_prompt}")
    
    try:
        result = p.call_model(test_prompt)
        print(f"[TEST] Received response (length={len(result)}): {result[:200]}")
        
        # Validate we got a non-empty response
        assert result, "Expected non-empty response from LM Studio"
        assert len(result) > 0, "Response should have content"
        
        # Check it's not an error message
        assert not result.startswith("[error]"), f"Got error response: {result}"
        
        print("[TEST] ✓ LM Studio connectivity test PASSED")
        
    except Exception as e:
        print(f"[TEST] ✗ LM Studio connectivity test FAILED: {e}")
        raise


def test_build_prompt_with_outline():
    p = Provider(config={})
    full = p._build_prompt_from_prompt_and_outline("Please continue.", "Bullet 1\nBullet 2")
    assert "Outline so far" in full
    assert "Bullet 1" in full
    assert "Prompt:" in full


def test_local_stub_empty_text_returns_empty():
    p = Provider(config={})
    assert p._local_stub("", "condense", 0.5) == ""


def test_extract_text_formats():
    # string passthrough
    assert extract_text("hello") == "hello"

    # chat-style choices
    obj = {"choices": [{"message": {"content": "hi there"}}]}
    assert extract_text(obj) == "hi there"

    # outputs list should join parts
    obj2 = {"outputs": [{"text": "a"}, {"text": "b"}]}
    assert extract_text(obj2) == "a\nb"
