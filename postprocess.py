#!/usr/bin/env python3
"""
Post-processing module for cleaning up LLM responses.

Removes unwanted content like <think> tags and conversational fluff
that are inappropriate for an outliner application.
"""
import re
from typing import List, Tuple


def remove_think_tags(text: str) -> str:
    """Remove all content within <think>...</think> tags.

    Handles:
    - Case-insensitive matching
    - Multiline content
    - Multiple occurrences
    - Nested tags (removes outermost)

    Args:
        text: Input text potentially containing <think> tags

    Returns:
        Text with all <think> tags and their content removed
    """
    if not text:
        return text

    # Use DOTALL flag to match across newlines, IGNORECASE for case-insensitive
    # Non-greedy match to handle multiple tags correctly
    pattern = r'<think>.*?</think>'
    cleaned = re.sub(pattern, '', text, flags=re.DOTALL | re.IGNORECASE)

    # Clean up any extra whitespace left behind
    cleaned = re.sub(r'\n\s*\n\s*\n', '\n\n', cleaned)

    return cleaned.strip()


def remove_conversational_fluff(text: str) -> str:
    """Remove conversational prefixes and suffixes from LLM responses.

    Removes common patterns like:
    - "Would you like me to..."
    - "I can help you..."
    - "Here's what I've done..."
    - "Here's a structured summary..."
    - "Let me know if..."
    - "Is there anything else..."

    Args:
        text: Input text potentially containing conversational fluff

    Returns:
        Text with conversational patterns removed
    """
    if not text:
        return text

    # Define patterns to remove (case-insensitive)
    # These are common LLM conversational patterns
    patterns: List[Tuple[str, str]] = [
        # Prefix patterns (at start of text or after newlines)
        # More aggressive "Here's..." patterns that catch the whole intro line
        (r'(?i)^(?:sure[,!]?\s*)?(?:here\'s|here is)\s+.*?[:\n]\s*', ''),
        (r'(?i)^(?:i\'ve|i have)\s+(?:created|made|written).*?[:.\n]\s*', ''),
        (r'(?i)^(?:i\'ve|i have)\s+(?:generated|prepared).*?[:.\n]\s*', ''),
        (r'(?i)^(?:i can|i\'ll|i will)\s+(?:help|assist).*?[:.\n]\s*', ''),
        (r'(?i)^(?:let me|allow me to)\s+.*?[:.\n]\s*', ''),
        (r'(?i)^(?:certainly|absolutely|of course)[,!]?\s*', ''),
        
        # Remove horizontal rules (---, ===, etc.)
        (r'^\s*[-=*_]{3,}\s*$', ''),
        
        # Remove "based on" phrases at the start
        (r'(?i)^.*?based on (?:your|the) (?:provided )?content[:\n]\s*', ''),

        # Suffix patterns (at end of text or before final punctuation)
        (r'(?i)\s*(?:would you like|do you want|should i).*?[?.!]\s*$', ''),
        (r'(?i)\s*(?:let me know|please let me know).*?[?.!]\s*$', ''),
        (r'(?i)\s*(?:is there anything else|anything else).*?[?.!]\s*$', ''),
        (r'(?i)\s*(?:feel free to|don\'t hesitate to).*?[?.!]\s*$', ''),
        (r'(?i)\s*(?:hope this helps|i hope this).*?[?.!]\s*$', ''),

        # Question-based suffixes
        (r'(?i)\s*(?:does this|is this|will this).*?[?]\s*$', ''),
        (r'(?i)\s*(?:what do you think|how does (?:this|that)).*?[?]\s*$', ''),
    ]

    cleaned = text
    for pattern, replacement in patterns:
        cleaned = re.sub(pattern, replacement, cleaned, flags=re.MULTILINE)

    # Clean up extra whitespace
    cleaned = cleaned.strip()

    return cleaned


def clean_response(text: str) -> str:
    """Main entry point for cleaning LLM responses.

    Applies all cleaning steps in sequence:
    1. Remove <think> tags and content
    2. Remove conversational fluff
    3. Remove trailing commentary (often after ---)
    4. Remove horizontal rules and normalize whitespace

    Args:
        text: Raw LLM response text

    Returns:
        Cleaned text suitable for display in the outliner
    """
    if not text:
        return text

    # Don't process error messages
    if text.startswith('[error]'):
        return text

    # Apply cleaning steps in sequence
    cleaned = remove_think_tags(text)
    cleaned = remove_conversational_fluff(cleaned)

    # Remove trailing commentary that often appears after a horizontal rule
    # Pattern: optional whitespace, horizontal rule (with optional trailing spaces), 
    # then any trailing text. This catches things like:
    # "\n\n--- \n\nThis timeline covers..."
    # "\n\n---\n\nThis provides..."
    cleaned = re.sub(
        r'\n\s*[-=*_]{3,}\s*\n.*$',
        '',
        cleaned,
        flags=re.DOTALL
    )
    
    # Also catch trailing "This [something] provides/covers/includes..." without needing ---
    # This handles cases where the horizontal rule might have been removed already
    # Matches both "This covers..." and "This timeline covers..."
    cleaned = re.sub(
        r'\n\s*This\s+(?:.*?\s+)?(?:provides|covers|includes|outlines|summarizes).*$',
        '',
        cleaned,
        flags=re.DOTALL | re.IGNORECASE
    )
    
    # Remove lines that are just horizontal rules (---, ===, ***, ___, etc.)
    # This handles any remaining horizontal rules anywhere in the text
    cleaned = re.sub(r'^\s*[-=*_]{3,}\s*$', '', cleaned, flags=re.MULTILINE)
    
    # Normalize whitespace: max 1 blank line between text blocks (2 newlines total)
    cleaned = re.sub(r'\n\s*\n\s*\n+', '\n\n', cleaned)
    
    # Clean up any remaining multiple spaces or tabs
    cleaned = re.sub(r'[ \t]+', ' ', cleaned)
    
    cleaned = cleaned.strip()

    return cleaned
