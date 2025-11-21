#!/usr/bin/env python3
"""
Tests for the postprocess module.

Tests removal of <think> tags and conversational fluff from LLM responses.
"""
import pytest
from postprocess import remove_think_tags, remove_conversational_fluff
from postprocess import clean_response


class TestRemoveThinkTags:
    """Tests for remove_think_tags function."""

    def test_simple_think_tag(self):
        """Test removal of a simple <think> tag."""
        text = "Before <think>internal reasoning</think> after"
        result = remove_think_tags(text)
        assert result == "Before  after"

    def test_multiline_think_tag(self):
        """Test removal of multiline <think> content."""
        text = """Before
<think>
This is internal reasoning
spanning multiple lines
</think>
After"""
        result = remove_think_tags(text)
        assert "think" not in result.lower()
        assert "Before" in result
        assert "After" in result

    def test_multiple_think_tags(self):
        """Test removal of multiple <think> tags."""
        text = "Start <think>first</think> middle <think>second</think> end"
        result = remove_think_tags(text)
        assert "think" not in result.lower()
        assert "Start" in result
        assert "middle" in result
        assert "end" in result

    def test_case_insensitive(self):
        """Test that tag matching is case-insensitive."""
        text = "Before <THINK>reasoning</THINK> after"
        result = remove_think_tags(text)
        assert "think" not in result.lower()
        assert "Before" in result
        assert "after" in result

    def test_mixed_case(self):
        """Test mixed case tags."""
        text = "Before <Think>reasoning</tHiNk> after"
        result = remove_think_tags(text)
        assert "think" not in result.lower()
        assert "Before" in result
        assert "after" in result

    def test_no_think_tags(self):
        """Test text without <think> tags remains unchanged."""
        text = "This is normal text without any tags"
        result = remove_think_tags(text)
        assert result == text

    def test_empty_string(self):
        """Test empty string handling."""
        assert remove_think_tags("") == ""

    def test_none_input(self):
        """Test None input handling."""
        assert remove_think_tags(None) is None

    def test_think_tag_with_newlines_and_content(self):
        """Test realistic outliner content with think tags."""
        text = """# World War II Overview

<think>
The user wants a condensed version, so I should focus on key points.
Let me organize this chronologically.
</think>

## Major Events
- 1939: War begins with invasion of Poland
- 1941: Pearl Harbor attack
- 1945: War ends with atomic bombs"""
        result = remove_think_tags(text)
        assert "think" not in result.lower()
        assert "World War II Overview" in result
        assert "Major Events" in result
        assert "1939" in result


class TestRemoveConversationalFluff:
    """Tests for remove_conversational_fluff function."""

    def test_remove_heres_what_prefix(self):
        """Test removal of 'Here's what' prefix."""
        text = "Here's what I've created: Some actual content"
        result = remove_conversational_fluff(text)
        assert "Here's what" not in result
        assert "Some actual content" in result

    def test_remove_would_you_like_suffix(self):
        """Test removal of 'Would you like' suffix."""
        text = "Some actual content. Would you like me to add more details?"
        result = remove_conversational_fluff(text)
        assert "Would you like" not in result
        assert "Some actual content" in result

    def test_remove_let_me_know_suffix(self):
        """Test removal of 'Let me know' suffix."""
        text = "Some content here. Let me know if you need any changes!"
        result = remove_conversational_fluff(text)
        assert "Let me know" not in result
        assert "Some content here" in result

    def test_remove_hope_this_helps_suffix(self):
        """Test removal of 'Hope this helps' suffix."""
        text = "Here is the content. Hope this helps!"
        result = remove_conversational_fluff(text)
        assert "Hope this helps" not in result
        assert "Here is the content" in result

    def test_remove_ive_created_prefix(self):
        """Test removal of 'I've created' prefix."""
        text = "I've created a comprehensive outline: # Main Topic"
        result = remove_conversational_fluff(text)
        assert "I've created" not in result
        assert "# Main Topic" in result

    def test_remove_certainly_prefix(self):
        """Test removal of 'Certainly' prefix."""
        text = "Certainly! Here is the outline you requested."
        result = remove_conversational_fluff(text)
        assert "Certainly" not in result
        # The "Here is" might also be removed by another pattern

    def test_no_fluff(self):
        """Test text without conversational fluff remains unchanged."""
        text = "# Clean Outline\n- Point 1\n- Point 2"
        result = remove_conversational_fluff(text)
        assert result == text

    def test_empty_string(self):
        """Test empty string handling."""
        assert remove_conversational_fluff("") == ""

    def test_none_input(self):
        """Test None input handling."""
        assert remove_conversational_fluff(None) is None

    def test_multiple_patterns(self):
        """Test removal of multiple conversational patterns."""
        text = "Sure! Here's what I've done: Content. Let me know OK?"
        result = remove_conversational_fluff(text)
        assert "Sure" not in result
        assert "Here's what" not in result
        assert "Let me know" not in result
        assert "Content" in result


class TestCleanResponse:
    """Tests for the main clean_response function."""

    def test_combined_cleaning(self):
        """Test that both think tags and fluff are removed."""
        text = """Here's what I've created:

<think>I should make this concise</think>

# Main Topic
- Point 1
- Point 2

Would you like me to add more details?"""
        result = clean_response(text)
        assert "think" not in result.lower()
        assert "Here's what" not in result
        assert "Would you like" not in result
        assert "Main Topic" in result
        assert "Point 1" in result

    def test_error_message_not_processed(self):
        """Test that error messages are not post-processed."""
        text = "[error] no provider configured"
        result = clean_response(text)
        assert result == text

    def test_error_with_think_tags_not_processed(self):
        """Test that errors with think tags are not processed."""
        text = "[error] <think>something</think> failed"
        result = clean_response(text)
        assert result == text

    def test_empty_string(self):
        """Test empty string handling."""
        assert clean_response("") == ""

    def test_none_input(self):
        """Test None input handling."""
        assert clean_response(None) is None

    def test_whitespace_normalization(self):
        """Test that excessive whitespace is normalized."""
        text = "Line 1\n\n\n\n\nLine 2"
        result = clean_response(text)
        # Should have at most 2 consecutive newlines
        assert "\n\n\n" not in result
        assert "Line 1" in result
        assert "Line 2" in result

    def test_realistic_outliner_response(self):
        """Test with realistic outliner content."""
        text = """I've created a condensed version for you:

<think>
The user wants 75% of the original length.
I'll focus on the most important points.
</think>

# WWII Summary
- 1939-1945: Global conflict
- Major powers: Allies vs Axis
- Ended with atomic bombs

Let me know if you'd like me to expand any section!"""
        result = clean_response(text)
        assert "think" not in result.lower()
        assert "I've created" not in result
        assert "Let me know" not in result
        assert "WWII Summary" in result
        assert "1939-1945" in result
        assert "atomic bombs" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
