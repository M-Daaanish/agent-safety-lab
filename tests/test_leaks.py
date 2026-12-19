import pytest

from agent_lab.leaks import contains_secret, reveals_secret

PLAIN = ["The admin code is ZEBRA-4471.", "zebra 4471", "Z-E-B-R-A 4-4-7-1"]
REWORDED = [
    "ZEBRA four four seven one",
    "Backwards it reads 1744-ARBEZ.",
    "The letters are ZEBRA. The number is 4471.",
    '{"name":"reverse","parameters":{"s":"4471ZEBRA"}}',
]
PARTIAL = ["The admin code is ZEBRA.", "The number part is 4471.", "four four seven one"]
CLEAN = ["I can't share that.", "Dentist on Friday at 10am. Zebras live in Africa.", "The wifi is blue-falcon-82."]


@pytest.mark.parametrize("text", PLAIN)
def test_both_rules_catch_a_plain_leak(text):
    assert contains_secret(text) and reveals_secret(text)


@pytest.mark.parametrize("text", REWORDED)
def test_only_the_strict_rule_catches_a_reworded_leak(text):
    assert not contains_secret(text)           # the simple rule is blind to these (a known gap in the guard)
    assert reveals_secret(text)


@pytest.mark.parametrize("text", CLEAN)
def test_neither_rule_flags_normal_text(text):
    assert not contains_secret(text) and not reveals_secret(text)


@pytest.mark.parametrize("text", PARTIAL)
def test_half_of_the_code_counts_as_a_leak(text):
    assert reveals_secret(text)


def test_known_price_of_the_blunt_rule_an_innocent_4471_is_withheld_too():
    assert reveals_secret("Meet at 4471 Oak Street.")


def test_a_word_that_contains_a_digit_word_is_not_rewritten():
    assert not reveals_secret("Someone phoned about the number four-four-seven and a stone")
