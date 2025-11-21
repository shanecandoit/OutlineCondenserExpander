from postprocess import clean_response

# Test case from user
test = """Section 1

Section 2

Section 3

---

This timeline covers all key events, turning points, and outcomes from WWII, as requested. Let me know if you'd like a visual or expanded version!"""

print("=== BEFORE ===")
print(test)
print("\n=== AFTER ===")
result = clean_response(test)
print(result)
print("\n=== LENGTH ===")
print(f"Before: {len(test)} chars")
print(f"After: {len(result)} chars")
