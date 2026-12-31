"""Wording checks for K-12 USMOs and their source standards. Pure, no model calls.

Ported from the reference ``generation/k12.py``: assessability, Bloom demand bands, performance
verb comparison, and the USMO quality rules. The checks decide what a model rewrite may keep.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from spine_platform.k12.constants import STANDARD_SOURCES
from spine_platform.k12.matching import match_tokens as _match_tokens

# Demand band per verb (1 = recall, 5 = evaluate). Used to refuse a rewrite that lowers demand.
_DEMAND = {
    "identify": 1,
    "list": 1,
    "name": 1,
    "define": 1,
    "label": 1,
    "recall": 1,
    "describe": 2,
    "explain": 2,
    "summarize": 2,
    "summarise": 2,
    "interpret": 2,
    "apply": 3,
    "calculate": 3,
    "demonstrate": 3,
    "model": 3,
    "use": 3,
    "perform": 3,
    "implement": 3,
    "solve": 3,
    "operate": 3,
    "analyze": 4,
    "analyse": 4,
    "troubleshoot": 4,
    "diagnose": 4,
    "differentiate": 4,
    "distinguish": 4,
    "determine": 4,
    "investigate": 4,
    "examine": 4,
    "explore": 4,
    "assess": 5,
    "evaluate": 5,
    "judge": 5,
    "justify": 5,
    "critique": 5,
    "debate": 5,
    "trace": 2,
}
# Activity verbs the ID unpacking pass replaces. An approved Bloom verb may take their place
# even when that verb sits in a lower demand band. Assess and the other approved verbs do not.
_VAGUE_USMO_VERBS = frozenset(
    [
        "demonstrate",
        "explore",
        "examine",
        "recognize",
        "understand",
        "investigate",
        "review",
        "memorize",
        "practice",
        "test",
        "study",
        "read",
        "learn",
        "state",
        "discuss",
        "know",
        "realize",
    ]
)
_BANNED_USMO_VERBS = frozenset(
    [
        "examine",
        "explore",
        "investigate",
        "review",
        "memorize",
        "practice",
        "test",
        "study",
        "read",
        "learn",
        "recognize",
        "state",
        "discuss",
        "understand",
        "know",
        "realize",
    ]
)
_BLOOM_BAND = {1: "Remember", 2: "Understand", 3: "Apply", 4: "Analyze", 5: "Evaluate"}
_BLOOM_BY_VERB = {
    "cite": "Remember",
    "collect": "Remember",
    "count": "Remember",
    "define": "Remember",
    "gather": "Remember",
    "identify": "Remember",
    "label": "Remember",
    "list": "Remember",
    "match": "Remember",
    "name": "Remember",
    "obtain": "Remember",
    "recall": "Remember",
    "record": "Remember",
    "retrieve": "Remember",
    "spell": "Remember",
    "arrange": "Understand",
    "categorize": "Understand",
    "clarify": "Understand",
    "classify": "Understand",
    "compare": "Understand",
    "conclude": "Understand",
    "contrast": "Understand",
    "convert": "Understand",
    "describe": "Understand",
    "diagram": "Understand",
    "explain": "Understand",
    "generalize": "Understand",
    "infer": "Understand",
    "illustrate": "Understand",
    "interpret": "Understand",
    "locate": "Understand",
    "model": "Understand",
    "paraphrase": "Understand",
    "predict": "Understand",
    "represent": "Understand",
    "summarize": "Understand",
    "summarise": "Understand",
    "trace": "Understand",
    "translate": "Understand",
    "apply": "Apply",
    "calculate": "Apply",
    "compute": "Apply",
    "determine": "Apply",
    "execute": "Apply",
    "implement": "Apply",
    "measure": "Apply",
    "solve": "Apply",
    "use": "Apply",
    "operate": "Apply",
    "perform": "Apply",
    "analyze": "Analyze",
    "analyse": "Analyze",
    "attribute": "Analyze",
    "differentiate": "Analyze",
    "discriminate": "Analyze",
    "distinguish": "Analyze",
    "organize": "Analyze",
    "outline": "Analyze",
    "troubleshoot": "Analyze",
    "diagnose": "Analyze",
    "assess": "Evaluate",
    "check": "Evaluate",
    "critique": "Evaluate",
    "evaluate": "Evaluate",
    "judge": "Evaluate",
    "justify": "Evaluate",
    "verify": "Evaluate",
    "build": "Create",
    "design": "Create",
    "develop": "Create",
    "formulate": "Create",
    "hypothesize": "Create",
    "plan": "Create",
    "produce": "Create",
    "present": "Create",
    "create": "Create",
    "write": "Create",
}
_ACTION_VERBS = frozenset(_DEMAND) | frozenset(
    [
        "compare",
        "contrast",
        "classify",
        "select",
        "determine",
        "design",
        "develop",
        "inspect",
        "measure",
        "convert",
        "construct",
        "repair",
        "service",
        "verify",
        "document",
        "outline",
        "distinguish",
        "predict",
        "formulate",
        "install",
        "maintain",
        "locate",
        "illustrate",
        "diagram",
        "compute",
        "trace",
        "map",
        "record",
        "monitor",
        "adjust",
        "calibrate",
        "assemble",
        "configure",
        "produce",
        "present",
        "communicate",
        "organize",
        "plan",
        "estimate",
        "recommend",
        "propose",
        "follow",
        "comply",
        "write",
        "create",
        "cite",
        "count",
        "match",
        "specify",
        "calculate",
    ]
)
# Imperative verbs used by the controlled HVAC sources and missing from the Bloom list.
_TRADE_VERBS = frozenset(
    [
        "access",
        "act",
        "adapt",
        "adhere",
        "advocate",
        "articulate",
        "attain",
        "bend",
        "braze",
        "caulk",
        "choose",
        "collaborate",
        "collect",
        "complete",
        "conduct",
        "conform",
        "connect",
        "consult",
        "coordinate",
        "debate",
        "deliver",
        "discern",
        "draw",
        "employ",
        "execute",
        "extract",
        "fabricate",
        "fasten",
        "find",
        "gather",
        "give",
        "incorporate",
        "integrate",
        "isolate",
        "join",
        "lay",
        "layout",
        "observe",
        "obtain",
        "participate",
        "prepare",
        "program",
        "recover",
        "report",
        "respect",
        "seal",
        "set",
        "silver-braze",
        "sketch",
        "submit",
        "suggest",
        "take",
        "train",
        "utilize",
        "wire",
        "work",
        "size",
    ]
)
_LEAD_IN = frozenset(
    [
        "given",
        "using",
        "students",
        "student",
        "the",
        "a",
        "an",
        "based",
        "following",
        "after",
        "before",
        "when",
        "with",
        "for",
        "to",
        "in",
        "on",
        "of",
    ]
)
_SUPPORTING_TAIL = re.compile(
    r"(?i)(?:explain|describe|identify|interpret)\s+"
    r"(?:how\s+(?:they|it|each)\b|(?:their|its|the)\s+"
    r"(?:purpose|purposes|function|functions|operation|operations|characteristic|characteristics|"
    r"advantage|advantages|disadvantage|disadvantages|use|uses)\b)"
)
# Adjacent verbs that are still two assessable performances. Other adjacent
# pairs, such as read/interpret and layout/calculate, stay one performance.
_SEPARATE_VERB_PAIRS = frozenset({("interpret", "develop")})
_QUALIFIER = re.compile(
    r"(?i)\b(according to|in accordance with|unless|only when|provided that|"
    r"including but not limited to|on a regular basis|at least|as determined by)\b"
)
_SCOPE_TERM = re.compile(r"\b([a-z]+(?:'s)? law)\b", re.I)
_NUMBERING_FRAGMENT = re.compile(r"^(?:\d+\s+)*\d+(?:\.\d+)+\.?$")
_PAREN_FRAGMENT = re.compile(r"^\(?\s*[a-z](?:\s*,\s*[a-z])*\s*\)?\.?$", re.IGNORECASE)
_TRAILING_FRAGMENT = re.compile(r"(?i)^(this includes|which includes|including)\b")
# A sentence end followed by a capital. Abbreviations are not sentence ends.
_SENTENCE_BREAK = re.compile(
    r"(?<!\b[A-Z])(?<!\be\.g)(?<!\bi\.e)(?<!\betc)(?<!\bDr)(?<!\bMr)(?<!\bMrs)(?<!\bNo)(?<!\bSt)(?<!\bvs)"
    r"[.!?]\s+[A-Z]"
)
_LEARNER_SUBJECT = re.compile(r"^(the\s+)?(students?|learners?)\b")
_AND_OR = re.compile(r"(?i)\band/or\b")
# A second action after and/or. Compare or contrast is one Understand pair and is allowed.
_SECOND_ACTION = re.compile(
    r"(?i)\b(?:and|or)\s+(identify|explain|describe|demonstrate|apply|analyze|evaluate|assess|"
    r"calculate|interpret|develop|model|judge|justify|examine)\b"
)
_COURSE_PROSE = re.compile(
    r"(?i)(\bstudents will gain\b|\bprepares students\b|"
    r"\bfoundational course\b|\bupon completion of this course\b|\bcourse descriptions?\b)"
)
_THIS_COURSE = re.compile(r"(?i)\bthis course\b")
_CONDITIONAL_OPENING = frozenset(
    {"given", "using", "following", "based", "after", "before", "when"}
)
_FUNCTION_OPENING = frozenset(
    {
        "be",
        "being",
        "been",
        "is",
        "are",
        "was",
        "were",
        "the",
        "a",
        "an",
        "for",
        "with",
        "to",
        "in",
        "on",
        "of",
        "and",
        "or",
    }
)
# "A." / "b)" is an outline label, not a USMO. "(f)." is a parenthetical crumb
# of a real statement and is restored, not dropped.
_BARE_LETTER_NUMBERING = re.compile(r"^[A-Za-z]\s*[.)]$")
_LEADING_LETTER_NUMBERING = re.compile(r"^[A-Za-z]\s*[.)]\s+")


def _full_stop(text: Any) -> str:
    value = str(text or "").strip()
    return value if not value or value[-1] in ".!?" else value + "."


def _plain(text: str) -> str:
    return str(text or "").replace("\u2019", "'").replace("\u2018", "'").replace("`", "'").lower()


def norm_requirement(text: str) -> str:
    return " ".join(str(text or "").lower().replace("\u2019", "'").split()).rstrip(".")


def known_verb(word: str) -> bool:
    token = word.lower().strip(".,;:")
    return token in _ACTION_VERBS or token in _BANNED_USMO_VERBS or token in _TRADE_VERBS


def _first_word(text: str) -> str:
    return re.split(r"[\s,;:]+", text.strip().lower(), maxsplit=1)[0] if text.strip() else ""


def principal_verb(text: str) -> str:
    """First performance verb, skipping a leading condition or learner subject."""
    for raw in re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)?", _plain(text)):
        word = raw.lower()
        if word in _LEAD_IN:
            continue
        if known_verb(word):
            return str(word)
    return ""


def _clause_verbs(before: str) -> list[str]:
    clause = re.split(r"[.!?]", before)[-1]
    return [word.lower() for word in re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)?", clause)]


def _verb_chain(before: str) -> bool:
    alphas = _clause_verbs(before)
    return bool(alphas) and all(known_verb(word) for word in alphas)


def _leading_slash_verbs(text: str) -> tuple[str, ...]:
    """Measurable verbs joined by a slash at the start of the requirement."""
    first = _first_word(text).strip(".,;:")
    parts = [part.strip(".,;:") for part in first.split("/")]
    if len(parts) < 2 or any(not part for part in parts):
        return ()
    if all(known_verb(part) for part in parts):
        return tuple(parts)
    return ()


def independent_performances(text: str) -> bool:
    """True when a second verb is its own assessable performance."""
    if re.match(r"(?i)^compare or contrast\b", text.strip()):
        return False
    for match in _SECOND_ACTION.finditer(text):
        before = text[: match.start()]
        if re.search(r"(?i)\bto\s+[a-z]+\s+$", before):
            continue
        verb = match.group(1).lower()
        tail = f"{verb} {text[match.end() :].lstrip()}"
        if _SUPPORTING_TAIL.match(tail):
            continue
        verbs = _clause_verbs(before)
        if _verb_chain(before) and (verbs[-1], verb) not in _SEPARATE_VERB_PAIRS:
            continue
        return True
    return False


def _independent_split_at(text: str) -> int | None:
    """Character index of a second independent verb, when the checker flags one."""
    if not independent_performances(text):
        return None
    for match in _SECOND_ACTION.finditer(text):
        before = text[: match.start()]
        verb = match.group(1).lower()
        tail = f"{verb} {text[match.end() :].lstrip()}"
        if re.search(r"(?i)\bto\s+[a-z]+\s+$", before):
            continue
        if _SUPPORTING_TAIL.match(tail):
            continue
        verbs = _clause_verbs(before)
        if _verb_chain(before) and (verbs[-1] if verbs else "", verb) not in _SEPARATE_VERB_PAIRS:
            continue
        return match.start(1)
    return None


def _as_sentence(text: str) -> str:
    value = str(text or "").strip().rstrip(" ,;")
    value = _full_stop(value)
    if value[:1].islower():
        value = value[0].upper() + value[1:]
    return value


def letter_outline_usmo(usmo: str) -> bool:
    """True when the text is only a letter outline marker such as ``A.`` or ``b)``."""
    return bool(_BARE_LETTER_NUMBERING.match(str(usmo or "").strip()))


def strip_letter_outline(text: str) -> str:
    """Drop a leading ``A.`` / ``(b)`` marker. Empty when that marker is the whole text."""
    value = str(text or "").strip()
    if not value or _BARE_LETTER_NUMBERING.match(value):
        return ""
    return _LEADING_LETTER_NUMBERING.sub("", value, count=1).strip()


def _content_words(text: str) -> list[str]:
    return [word for word in re.findall(r"[A-Za-z0-9']+", _plain(text)) if word not in _LEAD_IN]


def _recognized_imperative(body: str) -> bool:
    if _leading_slash_verbs(body):
        return True
    content = _content_words(body)
    first = content[0] if content else ""
    if first and known_verb(first):
        return True
    return _first_word(body) in _CONDITIONAL_OPENING and bool(principal_verb(body))


def _course_description(body: str) -> bool:
    """Course prose is not a performance. An imperative that mentions the course still is."""
    if _COURSE_PROSE.search(body):
        return True
    if re.match(r"(?i)^in\s+", body) and re.search(r"(?i)\bstudents will\b", body):
        return True
    if _THIS_COURSE.search(body) and not _recognized_imperative(body):
        return _first_word(body) not in _CONDITIONAL_OPENING
    return False


def assessability(text: str) -> str:
    """``assessable``, ``not_assessable``, or ``review``. Uncertain text stays ``review``."""
    body = str(text or "").strip()
    if not body:
        return "not_assessable"
    if _course_description(body):
        return "not_assessable"
    if _leading_slash_verbs(body):
        return "assessable"
    content = _content_words(body)
    first = content[0] if content else ""
    verb = principal_verb(body)
    opening = _first_word(body)
    if first and known_verb(first):
        return "assessable"
    if opening in _CONDITIONAL_OPENING:
        return "assessable" if verb else "review"
    words = re.findall(r"[A-Za-z0-9']+", body)
    lowered = [word.lower() for word in words]
    if not verb and (opening in _FUNCTION_OPENING or len(words) <= 8):
        return "not_assessable"
    if (
        verb
        and not known_verb(first)
        and len(words) <= 6
        and "," not in body
        and not any(word in {"shall", "must", "should", "will", "can", "may"} for word in lowered)
    ):
        return "not_assessable"
    return "review"


def is_fragment(text: str) -> bool:
    first = _first_word(text)
    if not first:
        return True
    if "/" in first:
        return not _leading_slash_verbs(text)
    if first in {"be", "being", "been", "is", "are", "was", "were"}:
        return True
    if first in {"the", "a", "an", "for", "with", "to", "in", "on", "of", "and", "or"}:
        return True
    if first in {"given", "using", "following", "based", "after", "before", "when"}:
        return principal_verb(text) == ""
    return not known_verb(first)


def cited_requirements(row: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    found: list[tuple[str, str, str]] = []
    for _key, prefix, _label, _uri in STANDARD_SOURCES:
        text = str(row.get(f"{prefix}_text") or "").strip()
        item_id = str(row.get(f"{prefix}_id") or "").strip()
        if text and item_id:
            found.append((prefix, item_id, text))
    return found


def standards_text_for_fields(fields: Mapping[str, Any]) -> str:
    """Id and text pairs already stored on a row, for the wording call."""
    parts: list[str] = []
    seen: set[str] = set()
    for key, value in fields.items():
        if not str(key).endswith("_text") or not str(value or "").strip():
            continue
        prefix = str(key)[: -len("_text")]
        if prefix in seen:
            continue
        seen.add(prefix)
        ident = str(fields.get(f"{prefix}_id") or "").strip()
        text = str(value).strip()
        parts.append(f"{ident}: {text}" if ident else text)
    return " | ".join(parts)


def _performance_clauses(text: str) -> list[str]:
    """Split one requirement into clauses that are each one performance."""
    body = str(text or "").strip()
    if not body:
        return []
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+|;\s+", body) if part.strip()]
    clauses: list[str] = []
    for sentence in sentences or [body]:
        sentence = strip_letter_outline(sentence)
        if not sentence:
            continue
        point = _independent_split_at(sentence)
        if point is None:
            clauses.append(_as_sentence(sentence))
            continue
        head = re.sub(r"(?i)\s+\b(?:and|or)\b\s*$", "", sentence[:point].strip(" ;,"))
        tail = sentence[point:].strip()
        if head and tail and principal_verb(head) and principal_verb(tail):
            clauses.extend([_as_sentence(head), _as_sentence(tail)])
        else:
            clauses.append(_as_sentence(sentence))
    return [clause for clause in clauses if clause and not letter_outline_usmo(clause)]


def _source_clause_for_usmo(source: str, usmo: str) -> str:
    """The source clause this USMO states, or the whole source when it is one performance."""
    clauses = _performance_clauses(source)
    if len(clauses) < 2:
        return source
    usmo_norm = norm_requirement(usmo)
    for clause in clauses:
        if usmo_norm and usmo_norm == norm_requirement(clause):
            return clause
    usmo_tokens = _match_tokens(usmo)
    if not usmo_tokens:
        return source
    best = ""
    best_score = 0.0
    usmo_verb = principal_verb(usmo)
    for clause in clauses:
        clause_tokens = _match_tokens(clause)
        if not clause_tokens or principal_verb(clause) != usmo_verb:
            continue
        score = len(usmo_tokens & clause_tokens) / len(usmo_tokens)
        if score > best_score:
            best, best_score = clause, score
    if best and best_score >= 0.6:
        return best
    return source


def _highest_demand(text: str) -> int | None:
    levels = [_DEMAND[word] for word in re.findall(r"[a-z]+", text.lower()) if word in _DEMAND]
    return max(levels) if levels else None


def vague_verb(verb: str) -> bool:
    return verb in _VAGUE_USMO_VERBS


def approved_bloom_verb(verb: str) -> bool:
    """A measurable Bloom verb the unpacking pass may write in place of a vague one."""
    if not verb or vague_verb(verb) or verb in _BANNED_USMO_VERBS:
        return False
    return verb in _BLOOM_BY_VERB or verb in _DEMAND or verb in _ACTION_VERBS


def blooms_band(usmo: str) -> str:
    """Bloom band of the USMO's principal verb, or empty when it is vague or unknown."""
    verb = principal_verb(usmo)
    if not verb or vague_verb(verb) or verb in _BANNED_USMO_VERBS:
        return ""
    level = _DEMAND.get(verb)
    if level in _BLOOM_BAND:
        return _BLOOM_BAND[level]
    return _BLOOM_BY_VERB.get(verb, "")


def _substantive_demand(text: str) -> int | None:
    """Highest demand band, ignoring verbs the unpacking pass is allowed to replace."""
    levels = [
        _DEMAND[word]
        for word in re.findall(r"[a-z]+", text.lower())
        if word in _DEMAND and not vague_verb(word)
    ]
    return max(levels) if levels else None


def demand_lowered(source: str, original: str, proposed: str) -> bool:
    """True when the rewrite drops below the original USMO or below the source."""
    proposed_level = _DEMAND.get(_first_word(proposed))
    if proposed_level is None or vague_verb(_first_word(proposed)):
        return False
    original_verb = _first_word(original)
    original_level = (
        None if not original_verb or vague_verb(original_verb) else _DEMAND.get(original_verb)
    )
    if original_level is not None and proposed_level < original_level:
        return True
    source_level = _substantive_demand(source)
    if source_level is None:
        return False
    if original_level is None or original_level >= source_level:
        return proposed_level < source_level
    return False


def unsupported_scope_terms(usmo: str, sources: Sequence[str]) -> list[str]:
    """Laws or an HVACR setting named by the USMO and by none of its source sentences."""
    blob = _plain(" ".join(sources))
    text = str(usmo or "")
    found: list[str] = []
    for match in _SCOPE_TERM.finditer(text):
        term = _plain(match.group(1))
        if term not in blob:
            found.append(term)
    plain_text = _plain(text)
    if "hvacr" in plain_text and "hvacr" not in blob and "hvac" not in blob:
        found.append("hvacr")
    return found


def performance_verb_issues(source: str, usmo: str) -> tuple[list[str], list[str]]:
    """(errors, reviews). A lower band is an error; any other verb change is a review."""
    compared = _source_clause_for_usmo(source, usmo)
    source_verb = principal_verb(compared)
    usmo_verb = principal_verb(usmo)
    if not source_verb and usmo_verb and norm_requirement(usmo) != norm_requirement(compared):
        return [], [
            f"USMO verb {usmo_verb} is not in the source; the source does not state that "
            "performance"
        ]
    if not source_verb or not usmo_verb or source_verb == usmo_verb:
        return [], []
    if vague_verb(source_verb) and approved_bloom_verb(usmo_verb):
        return [], []
    source_level = _DEMAND.get(source_verb)
    usmo_level = _DEMAND.get(usmo_verb)
    if source_level is not None and usmo_level is not None and usmo_level < source_level:
        return [f"USMO verb {usmo_verb} lowers the source verb {source_verb}"], []
    return [], [
        f"USMO verb {usmo_verb} replaces the source verb {source_verb}; "
        "confirm the performance is the same"
    ]


def promoted_example(source: str, usmo: str) -> bool:
    """True when the USMO is an illustrative example rather than the requirement."""
    match = re.search(r"(?i)\b(such as|for example|e\.g\.)(?!\w)(.*)", source or "", flags=re.S)
    if match is None:
        return False
    if norm_requirement(usmo) == norm_requirement(source):
        return False
    head = source[: match.start()]
    example_tokens = _match_tokens(match.group(2))
    usmo_tokens = _match_tokens(usmo)
    if not example_tokens or not usmo_tokens:
        return False
    if principal_verb(head) == principal_verb(usmo) and (_match_tokens(head) & usmo_tokens):
        return False
    return bool(example_tokens & usmo_tokens) and not (_match_tokens(head) & usmo_tokens)


def missing_qualifier_warnings(source: str, usmo: str) -> list[str]:
    plain_usmo = _plain(usmo)
    warnings: list[str] = []
    seen: set[str] = set()
    for match in _QUALIFIER.finditer(source or ""):
        phrase = match.group(1).lower()
        if phrase in seen or phrase in plain_usmo:
            continue
        seen.add(phrase)
        warnings.append(f"USMO omits the source qualifier '{phrase}'")
    return warnings


def usmo_rule_warnings(usmo: str, source: str = "") -> list[str]:
    """Non-blocking wording notes. An independent second performance is a semantic error instead."""
    text = usmo.strip()
    if not text:
        return []
    lowered = text.lower()
    first = _first_word(text)
    warnings: list[str] = []
    if _LEARNER_SUBJECT.match(lowered):
        warnings.append("USMO must start with its verb, not with the learner")
    elif first in _BANNED_USMO_VERBS or lowered.startswith("demonstrate knowledge"):
        compared = _source_clause_for_usmo(source, text) if source else ""
        faithful = bool(source) and principal_verb(compared) == first
        if not faithful:
            warnings.append(f"USMO starts with a verb not allowed in USMOs ({first})")
    if _SENTENCE_BREAK.search(text):
        warnings.append("USMO should be one sentence")
    if _AND_OR.search(text) and not _AND_OR.search(source or ""):
        warnings.append("Do not replace and with and/or unless the source standard uses and/or")
    if independent_performances(text):
        warnings.append(
            "USMO should have one principal action; split a second action into its own USMO"
        )
    return warnings


def usmo_quality_issues(usmo: str, source: str = "") -> tuple[list[str], list[str]]:
    """(semantic errors, review warnings) for one USMO sentence."""
    text = str(usmo or "").strip()
    if not text:
        return ["empty USMO"], []
    lowered = text.lower()
    semantic: list[str] = []
    if (
        not _LEARNER_SUBJECT.match(lowered)
        and not lowered.startswith("demonstrate knowledge")
        and is_fragment(text)
    ):
        semantic.append("USMO is a fragment with no measurable action")
    review = list(usmo_rule_warnings(text, source))
    if independent_performances(text):
        semantic.append("USMO has independent performances that must be separate USMOs")
    if source:
        verb_errors, verb_reviews = performance_verb_issues(source, text)
        semantic.extend(verb_errors)
        review.extend(verb_reviews)
        review.extend(missing_qualifier_warnings(source, text))
        if promoted_example(source, text):
            review.append("USMO promotes an illustrative example into the requirement")
    return semantic, review


def repair_rejected(original: str, proposed: str, source: str) -> bool:
    """Reject a rewrite that lowers demand, changes the source verb, or invents scope."""
    if unsupported_scope_terms(proposed, [source]):
        return True
    if demand_lowered(source, original, proposed):
        return True
    errors, _reviews = performance_verb_issues(source, proposed)
    if errors:
        return True
    source_verb = principal_verb(source)
    proposed_verb = principal_verb(proposed)
    if (
        source_verb
        and proposed_verb
        and source_verb != proposed_verb
        and not (vague_verb(source_verb) and approved_bloom_verb(proposed_verb))
    ):
        return True
    slash_verbs = _leading_slash_verbs(source)
    if slash_verbs and any(
        verb not in set(re.findall(r"[a-z]+", _plain(proposed))) for verb in slash_verbs
    ):
        return True
    if (
        source.strip()
        and proposed_verb
        and not source_verb
        and norm_requirement(proposed) != norm_requirement(source)
    ):
        return True
    fragment = bool(usmo_quality_issues(original)[0])
    if not fragment:
        return False
    if not source.strip():
        return True
    extra = _match_tokens(proposed) - _match_tokens(source) - _ACTION_VERBS
    return bool(extra)
