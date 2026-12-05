"""Deterministic scope screen for goals and step text.

This is a conservative keyword filter, not a safety guarantee: the adult still reviews
and publishes every lesson. It exists so that the MVP never drafts, stores or narrates
instructions for the excluded categories, even when a step is marked adult_required and
even if a model returns one.
"""

from __future__ import annotations

import re

_EN = {
    "heat, cooking or fire": (
        r"cook\w*|stove|hob|oven|microwave|boil\w*|fry\w*|fried|steam\w*|kettle|toast(?:er|ing)?|grill\w*"
        r"|bak(?:e|es|ing)|heat\w*|hot (?:water|drink|oil|pan|plate|soup)|iron(?:ing|ed)?|flames?|fire"
        r"|lighter|candles?|matchsticks?|gas"
    ),
    "sharp tools": (
        # "sharpener" is deliberately not matched: packing one is not using a sharp tool.
        r"kni(?:fe|ves)|scissors|blades?|razors?|sharp|sharpen(?:s|ed|ing)?|cut(?:s|ting)?|chop\w*"
        r"|slic(?:e|es|ing)|peel(?:s|er|ing)?|grat(?:er|ing)|needles?|pins?"
    ),
    "medicine": r"medicin\w*|medication\w*|pills?|capsules?|syrup|vitamins?|inhaler|drugs?|ointment",
    "chemicals": (
        r"bleach|detergent|chemicals?|disinfect\w*|insecticide|pesticide|poison\w*"
        r"|cleaning (?:spray|fluid|liquid)"
    ),
    "electricity or appliances": (
        r"electric\w*|sockets?|outlets?|power (?:point|strip)|(?:un)?plug\w*|charg(?:er|ers|ing)"
        r"|extension cord|appliances?|hair ?dryer|blender|washing machine"
    ),
    "choking risks": (
        r"chok\w*|swallow\w*|balloons?|button batter(?:y|ies)|small (?:beads?|coins?|batter(?:y|ies)|magnets?|marbles?)"
    ),
    "unsupervised travel": (
        r"cross(?:ing)? the (?:road|street)|go(?:ing)? out alone|alone outside|unsupervised"
        r"|(?:take|ride|board) (?:the|a) (?:bus|train|mrt|taxi)|walk(?:ing)? to school"
    ),
    "climbing or heights": r"climb\w*|ladders?|balcon(?:y|ies)|roof|window ledge",
}

_ZH = {
    "heat, cooking or fire": r"煮|炒|蒸|烧|烤|炸|炉|灶|微波|热水|开水|点火|着火|火焰|打火机|蜡烛|火柴|熨|煤气",
    "sharp tools": r"刀|剪|锋利|针",
    "medicine": r"药",
    "chemicals": r"漂白|化学|洗涤剂|消毒|杀虫|农药",
    "electricity or appliances": r"电|插座|插头",
    "choking risks": r"吞|窒息|气球",
    "unsupervised travel": r"过马路|独自外出|一个人出门|坐公交|搭地铁|坐地铁",
    "climbing or heights": r"爬|梯子|阳台",
}

_COMPILED = [(reason, re.compile(rf"\b(?:{pattern})\b", re.IGNORECASE)) for reason, pattern in _EN.items()]
_COMPILED += [(reason, re.compile(pattern)) for reason, pattern in _ZH.items()]

SAFE_EXAMPLES = "Try a low-risk task such as packing a school bag, sorting clean socks or laying out a spoon and cup."


def unsafe_reason(*texts: str) -> str | None:
    """Return the excluded category the text touches, or None if nothing matched."""
    for text in texts:
        if not text:
            continue
        for reason, pattern in _COMPILED:
            if pattern.search(text):
                return reason
    return None


def refusal(reason: str) -> str:
    return f"HomeSteps does not build lessons involving {reason}. {SAFE_EXAMPLES}"
