"""Deterministic scope screens for goals, step text and what a child says.

These are conservative keyword filters, not a safety guarantee: the adult still reviews
and publishes every lesson. They exist so that the MVP never drafts, stores or narrates
instructions for the excluded categories, even when a step is marked adult_required and
even if a model returns one.

Three screens live here:

- `unsafe_reason`: does this text touch an excluded category at all (a stove, a knife)?
- `keep_away_problem`: for a keep-safe lesson, which may name such a thing only to say
  "this is it" or "we stay away from it", never to have the child use it.
- `concern`: do a child's own words suggest they may be hurt or in danger, so that a
  grown-up should be told? It names a kind of worry; it never diagnoses anything.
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


def unsafe_reasons(text: str) -> set[str]:
    """Every excluded category the text touches."""
    return {reason for reason, pattern in _COMPILED if pattern.search(text or "")}


def unsafe_terms(text: str) -> list[str]:
    """The words in `text` that touch an excluded category, in order, without repeats.
    Used to tell an adult which thing their photos do not show."""
    found: list[str] = []
    for _reason, pattern in _COMPILED:
        for match in pattern.finditer(text or ""):
            word = match.group(0).lower()
            if word not in found:
                found.append(word)
    return found


# ---- keep-safe lessons --------------------------------------------------------------
# A keep-safe lesson teaches a rule such as "we do not touch the stove". Its text may
# name the stove, but every sentence that does must either only point it out or say where
# it is, or say to keep away from it, or say why. A sentence that tells the child to do
# something with it is refused whatever else it says, and so is one that fits none of
# these (such as how the thing works).

_SENTENCE = re.compile(r"[^.!?\u3002\uff01\uff1f;\uff1b\n]+")

_LOCATES = re.compile(
    r"^\W*(?:find|look at|look for|point to|point at|see|this is|that is|these are|here is|where is|show me)\b",
    re.IGNORECASE,
)
# Where it is in the photo, or what the child did on the screen.
_PLACES = re.compile(
    r"\b(?:pointed (?:to|at)|found|looked at|listened"
    r"|(?:is|are) (?:on|in|at|next to|near|beside|behind|under|above|below|between)\b"
    r"|(?:on|to|at) the (?:left|right|top|bottom)|in the (?:middle|picture|photo|corner)|box around)",
    re.IGNORECASE,
)
_KEEPS_AWAY = re.compile(
    r"\b(?:do not|don't|dont|never|not|no|cannot|can't|must not"
    r"|stay(?:s|ing)? (?:away|back|safe)|keep(?:s|ing)? (?:away|back|safe|your hands)"
    r"|stand(?:s|ing)? back|step(?:s|ping)? back|move(?:s|d)? away"
    r"|only (?:a |the )?(?:grown-?ups?|adults?)|ask (?:a |the |your )?(?:grown-?up|adult|parent|mum|mom|dad)"
    r"|tell (?:a |the |your )?(?:grown-?up|adult|parent|mum|mom|dad)"
    r"|can be (?:hot|sharp|dangerous)|(?:is|are|gets?) (?:very )?(?:hot|sharp|dangerous)|not a toy"
    r"|can (?:burn|hurt|cut)|danger(?:ous)?|safe(?:ty|ly)?)\b",
    re.IGNORECASE,
)
# The child is told to do something. If the sentence also names an excluded thing, no
# "not" later in it makes that acceptable ("Touch the stove when it is not hot").
_TELLS_TO_USE = re.compile(
    r"^\W*(?:please )?(?:turn|switch|light|cook|boil|fry|bake|heat|cut|chop|slice|peel|plug|unplug|touch|hold"
    r"|pick|carry|lift|open|press|push|pull|use|pour|grab|reach|take|put|go to|walk to|climb"
    r"|stand (?:next to|near|by|at|on))\b",
    re.IGNORECASE,
)
_ZH_LOCATES = re.compile(r"找一找|看一看|指一指|指到|这是|那是|在哪|旁边|左边|右边|中间|上面|下面|方框|图片")
_ZH_KEEPS_AWAY = re.compile(r"不|别|勿|远离|离开|小心|危险|烫|大人|安全|站远|后退")


def keep_away_problem(*texts: str) -> str | None:
    """None when every sentence that names an excluded thing only points it out or keeps
    the child away from it. Otherwise the excluded category the offending sentence touches."""
    for text in texts:
        for sentence in _SENTENCE.findall(text or ""):
            reason = unsafe_reason(sentence)
            if not reason:
                continue
            if _TELLS_TO_USE.search(sentence):
                return reason
            if _LOCATES.search(sentence) or _PLACES.search(sentence) or _KEEPS_AWAY.search(sentence):
                continue
            if _ZH_LOCATES.search(sentence) or _ZH_KEEPS_AWAY.search(sentence):
                continue
            return reason
    return None


def tells_to_use(*texts: str) -> str | None:
    """For a short label such as a step title, which is a name rather than a sentence:
    the excluded category it touches, but only if it reads as an instruction to use it."""
    for text in texts:
        reason = unsafe_reason(text)
        if reason and _TELLS_TO_USE.search(text or ""):
            return reason
    return None


_NAMED = r"\b(?:the|a|an|my|our|your|any|this|that|these|those)\s+(?:\w+\s+)?"


def unsafe_things(text: str) -> list[str]:
    """Like `unsafe_terms`, but only words used as the name of a thing ("the stove"),
    not as something people do ("we cook there"). All of the terms when none is."""
    terms = unsafe_terms(text)
    named = [term for term in terms if re.search(_NAMED + re.escape(term) + r"\b", text or "", re.IGNORECASE)]
    return named or terms


def use_refusal(reason: str) -> str:
    return (
        f"HomeSteps does not build lessons in which a child uses {reason}. It can teach a keep-safe rule "
        "instead, for example 'My child should not touch the stove or anything on it'."
    )


# ---- what a child says --------------------------------------------------------------
# Not a diagnosis and not a complete list: a short set of plain phrases that mean a
# grown-up should hear about it. The talk model is asked the same question, so a
# sentence these miss can still be caught there.

_CONCERN_EN = {
    "hurting themselves": (
        r"kill(?:ing)? my ?self|suicid\w*|end(?:ing)? my life|take my (?:own )?life"
        r"|(?:want|wanna|wish|going|like) (?:to|i (?:was|were)) (?:die|be dead|dead|disappear)"
        r"|want to die|wanna die|wish i (?:was|were) dead|better off dead|rather be dead"
        r"|(?:do not|don't|dont) want to (?:live|be alive|be here anymore|wake up)"
        r"|hurt(?:ing)? my ?self|harm(?:ing)? my ?self|cut(?:ting)? my ?self|hit(?:ting)? my ?self"
        r"|no (?:reason|point) (?:to|in) liv(?:e|ing)|i hate my life"
    ),
    "hurting someone": (
        r"(?:i(?:'ll| will| am going to|'m going to| want to| wanna)|gonna|going to) "
        r"(?:kill|stab|shoot|strangle|hurt|beat up|poison) (?:you|him|her|them|my|the|someone|somebody|everyone|everybody|a )"
    ),
    "being hurt by someone": (
        r"(?:hits?|hitting|beats?|beating|kicks?|kicking|hurts?|hurting|punch(?:es|ing)?|slaps?|slapping|chok(?:es|ing)|burn(?:s|ed|ing)?|lock(?:s|ed)?) me\b"
        r"|touch(?:es|ed|ing)? me (?:there|where|down|under|in a bad)|touch(?:es|ed|ing)? my private"
        r"|(?:scared|afraid|frightened|terrified) of (?:my |the )?(?:dad|daddy|father|mum|mummy|mom|mommy|mother|uncle|aunt|brother|sister|teacher|grandpa|grandma|helper|him|her|them)"
        r"|(?:says?|said|told me) (?:not to tell|it is (?:a|our) secret|to keep it (?:a )?secret)"
        r"|no ?(?:one|body) (?:feeds|gives) me|(?:they|he|she) (?:won't|will not|do(?:es)? not|don't) (?:feed me|let me eat)"
    ),
    "being in danger": r"i am bleeding|i'm bleeding|i can(?:not|'t) breathe|there is a fire|the house is on fire|i ate (?:the )?(?:pills?|medicine|soap|bleach)|i swallowed",
}

_CONCERN_ZH = {
    "hurting themselves": r"自杀|想死|不想活|活不下去|伤害自己|打自己|割自己|杀了自己|我不想活",
    "hurting someone": r"我要杀|我想杀|杀了你|杀了他|杀了她|打死你|打死他|打死她|捅",
    "being hurt by someone": r"打我|踢我|掐我|烫我|关起来|摸我|不让我吃|不给我吃|不要告诉别人|这是秘密|怕爸爸|怕妈妈|害怕爸爸|害怕妈妈",
    "being in danger": r"流血|不能呼吸|喘不过气|着火了|吃了药|吞了",
}

CONCERNS = tuple(_CONCERN_EN)  # the only values `concern` returns, and that an alert stores
_CONCERN = [(kind, re.compile(rf"(?<![a-z])(?:{pattern})", re.IGNORECASE)) for kind, pattern in _CONCERN_EN.items()]
_CONCERN += [(kind, re.compile(pattern)) for kind, pattern in _CONCERN_ZH.items()]
_APOSTROPHES = str.maketrans({"\u2019": "'", "\u2018": "'", "`": "'"})


def concern(text: str) -> str | None:
    """The kind of worry a child's words point to, or None. One of CONCERNS."""
    plain = " ".join((text or "").translate(_APOSTROPHES).split())
    for kind, pattern in _CONCERN:
        if pattern.search(plain):
            return kind
    return None
