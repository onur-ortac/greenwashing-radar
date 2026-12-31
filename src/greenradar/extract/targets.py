"""Rule-based extraction of climate targets and claims (TR + EN)."""

from __future__ import annotations

import re

from ..models import Document, Target, TargetType

_SENT_SPLIT = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÇĞİÖŞÜ0-9•▪-])|\n(?=[•▪\-–]\s)")

PCT = re.compile(
    r"(?:%\s?(\d{1,3}(?:[.,]\d+)?)|(\d{1,3}(?:[.,]\d+)?)\s?(?:%|percent|per\s+cent|yüzde))", re.I
)
PCT_TR_WORD = re.compile(r"yüzde\s?(\d{1,3})", re.I)
TARGET_YEAR = re.compile(
    r"(?:by|until|before|in|through|within|to)\s+(?:the\s+end\s+of\s+)?(?:FY\s?)?(20[2-6]\d)|"
    r"(20[2-6]\d)\s*(?:'?\s*(?:yılına|yılı\s+sonuna|e|a|ya|ye|’?e|’?a)\s+kadar|yılında|hedef)|"
    r"(20[2-6]\d)\s+(?:target|goal|hedef)",
    re.I,
)
BASE_YEAR = re.compile(
    r"(?:from|against|compared\s+(?:to|with)|relative\s+to|versus|vs\.?|over|baseline\s+(?:of|year)?)\s+(?:a\s+|the\s+|our\s+)?(?:FY\s?)?(20[0-2]\d|199\d)|"
    r"(20[0-2]\d|199\d)\s*(?:baseline|base[\s-]year|levels?|baz\s+yıl|baz\s+alınarak|yılına\s+(?:göre|kıyasla|oranla)|referans)|"
    r"(?:baz\s+yıl[ıi]?|base\s+year)\s*(?:olan|:|of|=)?\s*(20[0-2]\d|199\d)",
    re.I,
)
REDUCE = re.compile(r"reduc|cut|lower|decreas|abate|halv|azalt|düşür|indir", re.I)
NET_ZERO = re.compile(
    r"net[\s-]?zero|net[\s-]?sıfır|net\s+0\b|sıfır\s+net|climate\s+neutral(?:ity)?\b(?!.*operations)",
    re.I,
)
NEUTRAL = re.compile(
    r"carbon[\s-]neutral|karbon[\s-]nötr|carbon\s+neutrality|iklim\s+nötr|climate[\s-]neutral", re.I
)
RENEW = re.compile(
    r"(100|\d{2})\s?%\s+(?:renewable|yenilenebilir)|(?:renewable|yenilenebilir)[^.]{0,60}(100|\d{2})\s?%|%\s?(100|\d{2})\s+yenilenebilir|RE100",
    re.I,
)
INTENSITY = re.compile(
    r"intensity|per\s+(unit|tonne|ton|product|revenue|vehicle|employee)|yoğunlu|birim\s+başına|ton\s+başına",
    re.I,
)
COMMIT = re.compile(
    r"\b(aim|target|goal|commit|pledge|plan|strive|ambition|will|seek|hedef|taahhüt|amaçl|planl|hedefl)",
    re.I,
)
SCOPE_MENTION = re.compile(
    r"(?:scope|kapsam)s?\s*((?:\d\s*(?:,|and|&|\+|ve|-|–|/)?\s*){1,3})", re.I
)


NATIONAL = re.compile(
    r"(?:türkiye[’'`]?(nin|’nin)|ülkemizin)\s+(20\d\d\s+)?(net|karbon)|turkey[’']s|türkiye[’']s|country[’']s|ulusal\s+(net|hedef)|national\s+(net|target)|paris\s+agreement[’']s|eu[’']s",
    re.I,
)


def _year_near(sentence: str, pos: int, window: int = 80, after: int | None = None) -> int | None:
    """Target year (2020-2069) closest to a keyword position, later than `after` if given."""
    best = None
    for m in re.finditer(r"(?<!\d)(20[2-6]\d)(?!\d)", sentence):
        if after and int(m.group(1)) <= after:
            continue
        d = abs(m.start() - pos)
        if d <= window and (best is None or d < best[0]):
            best = (d, int(m.group(1)))
    return best[1] if best else None


NATIONAL_CTX = re.compile(
    r"türkiye|turkey|ülkemiz|\bcountry\b|national|ulusal|paris\s+(anlaşma|agreement)|"
    r"\beu\b|avrupa|europe|government|hükümet|\biea\b|\bipcc\b|fit\s+for\s+55|55[’']e\s+uyum|"
    r"küresel|\bglobal\b|dünya|\bworld\b|sektör|\bsector\b|\bindustry\b",
    re.I,
)
PAST = re.compile(
    r"\b(reduced|reached|achieved|cut|lowered|decreased)\b|azalttık|azaltılmıştır|azaltmıştır|"
    r"sağladık|sağlanmıştır|gerçekleştirdik|düşürdük|düşürülmüştür|ulaştık",
    re.I,
)
# "şirket" (the company) but not the generic plural "şirketler"; "şirketlerimiz" still counts
# through the possessive suffix.
FIRST_PERSON = re.compile(
    r"\b(we|our|us)\b|[ıiuü]m[ıiuü]z\b|[ıiuü]m[ıiuü]z[ıiuüdaenl]|yoruz\b|şirket(?!ler)|company|group\b|grup",
    re.I,
)


def _target_year_near(
    sentence: str, pos: int, lang: str, after: int | None = None, avoid: set | None = None
) -> int | None:
    """Pick the target year belonging to the keyword at `pos`.

    Uses explicit target-year phrases ("by 2030", "2030 yılına kadar"); Turkish puts the year
    before the verb phrase, English usually after, so ties are broken by language. Years
    already claimed by a net-zero phrase in the same sentence are avoided when possible.
    """
    cands = []
    for m in TARGET_YEAR.finditer(sentence):
        y = int(next(g for g in m.groups() if g))
        if after and y <= after:
            continue
        d = m.start() - pos
        pref = (d < 0) if lang == "tr" else (d > 0)
        cands.append((y in (avoid or set()), abs(d) * (0.6 if pref else 1.0), y))
    if not cands:
        return _year_near(sentence, pos, after=after)
    cands.sort()
    return cands[0][2]


def _scopes(sentence: str) -> list[str]:
    scopes: set[str] = set()
    for m in SCOPE_MENTION.finditer(sentence):
        for d in re.findall(r"[123]", m.group(1)):
            scopes.add(f"scope{d}")
    if not scopes and re.search(
        r"operational|operasyonel|own\s+operations|faaliyetlerimiz", sentence, re.I
    ):
        scopes = {"scope1", "scope2"}
    return sorted(scopes)


_CLAUSE_SEP = re.compile(r"[,;]\s+|\s(?:and|while|ve|ile)\s", re.I)
# A further percentage that is a coverage share or another topic, not a second reduction target.
_NOT_REDUCTION = re.compile(
    r"renewab|yenilenebilir|recycl|geri\s+dönüş|increas|improv|artır|arttır|supplier|tedarikçi",
    re.I,
)
_OTHER_TOPIC = re.compile(
    r"\b(water|waste|energy|electricity|su|suyu|atık|enerji|elektrik|klinker|clinker)", re.I
)
_EMISSION = re.compile(r"emission|emisyon|ghg|co2|carbon|karbon|sera\s+gaz", re.I)
# "64% of suppliers", "%64'ünün" (a share) or "%25'e düşürmek" (a level to reach, not a cut)
_NOT_A_CUT = re.compile(r"\s*(?:of\b|[’'](?:[ıiuü]n[ıiuü]n?|s[ıiuü]n[ıiuü]n?|y?[ea])\b)", re.I)
# Sentences with more percentages than this are flattened tables, where pairing is unreliable.
_MAX_PCTS = 4


def _pct_clauses(s: str, pcts: list[re.Match]) -> list[tuple[int, int]]:
    """Split a sentence into one (start, end) clause per percentage.

    The scope may come before its percentage ("Scope 3 emissions by 25%", usual in Turkish) or
    after it ("a 25% cut in Scope 3"). The order that pairs more percentages with a scope wins;
    ties go to the one with the shorter scope-to-percentage distances.
    """
    scopes = list(SCOPE_MENTION.finditer(s))
    before, after = [], []
    for i, p in enumerate(pcts):
        lo = pcts[i - 1].end() if i else 0
        hi = pcts[i + 1].start() if i + 1 < len(pcts) else len(s)
        before += [
            min(d)
            for d in [[p.start() - m.end() for m in scopes if lo <= m.start() < p.start()]]
            if d
        ]
        after += [
            min(d)
            for d in [[m.start() - p.end() for m in scopes if p.end() <= m.start() < hi]]
            if d
        ]
    scope_first = (-len(before), sum(before)) <= (-len(after), sum(after))

    cuts = [0]
    for p, nxt in zip(pcts, pcts[1:], strict=False):
        start, limit = p.end(), nxt.start()
        if scope_first:
            limit = next((m.start() for m in scopes if start <= m.start() < limit), limit)
        else:
            start = max([start, *(m.end() for m in scopes if start <= m.start() < limit)])
        seps = [m.start() for m in _CLAUSE_SEP.finditer(s, start, limit)]
        cuts.append(seps[-1] if seps else limit)
    return list(zip(cuts, cuts[1:] + [len(s)], strict=True))


def _reduction_targets(
    s: str, lang: str, b_year: int | None, claimed_years: set
) -> list[tuple[float, int | None, int | None, list[str], bool]]:
    """All reduction targets in a sentence: (pct, target year, base year, scopes, intensity).

    The first valid percentage is always a target. A further one only counts when it covers
    different scopes or has its own target year; otherwise it is more likely an interim result,
    a coverage share or a restatement.
    """
    pcts = sorted([*PCT.finditer(s), *PCT_TR_WORD.finditer(s)], key=lambda m: m.start())
    if not pcts:
        return []
    clauses = _pct_clauses(s, pcts)
    clause_scopes = [_scopes(s[a:b]) for a, b in clauses]
    out: list[tuple[float, int | None, int | None, list[str], bool]] = []
    for i, (pm, (a, b)) in enumerate(zip(pcts, clauses, strict=True)):
        pct = float(next(g for g in pm.groups() if g).replace(",", "."))
        if not 0 < pct <= 100:
            continue
        if PAST.search(s[max(0, pm.start() - 80) : pm.end() + 40]) and not re.search(
            r"\b(will|aim|target|plan)\b|hedef|amaçl|taahhüt",
            s[pm.end() : pm.end() + 80],
            re.I,
        ):
            continue  # an achievement ("we reduced ... by 22%"), not a target
        window = s[max(0, pm.start() - 150) : pm.end() + 60]
        if not 1 < len(pcts) <= _MAX_PCTS:
            y = _target_year_near(s, pm.start(), lang, after=b_year, avoid=claimed_years)
            return [(pct, y, b_year, _scopes(window), bool(INTENSITY.search(window)))]

        clause = s[a:b]
        bm = BASE_YEAR.search(clause)
        base = int(next(g for g in bm.groups() if g)) if bm else b_year
        # Turkish states the year before the percentage; a later one belongs to other text
        year_part = s[a : pm.end()] if lang == "tr" else clause
        own_years = [int(next(g for g in m.groups() if g)) for m in TARGET_YEAR.finditer(year_part)]
        own_year = any(not base or y > base for y in own_years)
        if own_year:
            y = _target_year_near(year_part, pm.start() - a, lang, after=base, avoid=claimed_years)
        elif lang == "tr" and out:
            y = out[-1][1]
        else:
            y = _target_year_near(s, pm.start(), lang, after=base, avoid=claimed_years)
        # "Scope 1 and 2 by 15% by 2025 and 42% by 2030": the second one shares the scopes
        nearby = [*reversed(clause_scopes[:i]), *clause_scopes[i + 1 :]]
        scopes = clause_scopes[i] or next((x for x in nearby if x), [])
        if out:
            if (
                _NOT_REDUCTION.search(clause)
                or (_OTHER_TOPIC.search(clause) and not _EMISSION.search(clause))
                or _NOT_A_CUT.match(s, pm.end())
            ):
                continue
            new_scopes = clause_scopes[i] and all(scopes != t[3] for t in out)
            new_year = own_year and all(y != t[1] for t in out)
            if not (new_scopes or new_year):
                continue
        out.append((pct, y, base, scopes, bool(INTENSITY.search(clause))))
    return out


def split_sentences(text: str) -> list[str]:
    """Sentence-split page text; table rows (with ' | ' cell separators) stay on their own."""
    segments: list[str] = []
    buf: list[str] = []
    for line in text.splitlines():
        if " | " in line or not line.strip():
            if buf:
                segments.append(" ".join(buf))
                buf = []
            if line.strip():
                segments.append(line.replace(" | ", " "))
            continue
        if buf and (re.match(r"^[•▪\-–]\s", line) or re.search(r"[.:;!?]$", buf[-1])):
            segments.append(" ".join(buf))
            buf = []
        buf.append(line.strip())
    if buf:
        segments.append(" ".join(buf))
    out = []
    for seg in segments:
        seg = re.sub(r"[ \t]+", " ", seg)
        out.extend(x.strip() for x in _SENT_SPLIT.split(seg) if x.strip())
    return out


def extract_targets(doc: Document) -> list[Target]:
    lang = doc.language
    targets: list[Target] = []
    seen: dict[tuple, list[Target]] = {}
    for page in doc.pages:
        for s in split_sentences(page.text):
            if len(s) < 20 or len(s) > 600:
                continue
            ty = TARGET_YEAR.search(s)
            t_year = int(next(g for g in ty.groups() if g)) if ty else None
            by = BASE_YEAR.search(s)
            b_year = int(next(g for g in by.groups() if g)) if by else None
            if b_year and t_year and b_year >= t_year:
                b_year = None
            found: list[
                tuple[TargetType, float | None, int | None, int | None, list[str], bool]
            ] = []
            national = NATIONAL.search(s) or (NATIONAL_CTX.search(s) and not FIRST_PERSON.search(s))
            claimed_years: set[int] = set()
            nz = NET_ZERO.search(s)
            if nz and not national:
                y = _target_year_near(s, nz.start(), lang, after=b_year)
                found.append((TargetType.NET_ZERO, None, y, None, [], False))
                claimed_years.add(y)
            nt = NEUTRAL.search(s)
            if nt and not nz and not national:
                y = _target_year_near(s, nt.start(), lang, after=b_year)
                found.append((TargetType.CARBON_NEUTRAL, None, y, None, [], False))
                claimed_years.add(y)
            rm = RENEW.search(s)
            if rm and t_year and COMMIT.search(s) and not national:
                found.append(
                    (
                        TargetType.RENEWABLE,
                        float(next((g for g in rm.groups() if g), 100)),
                        t_year,
                        None,
                        [],
                        False,
                    )
                )
            elif (
                REDUCE.search(s)
                and t_year
                and COMMIT.search(s)
                and not national
                and _EMISSION.search(s)
            ):
                found += [
                    (TargetType.REDUCTION, *t)
                    for t in _reduction_targets(s, lang, b_year, claimed_years)
                ]
            for kind, pct, year, base, scopes, intensity in found:
                if year is None or (kind == TargetType.RENEWABLE and not pct):
                    continue
                # same target restated elsewhere: keep the first, fill a missing base year.
                # Equal numbers for disjoint scopes are separate targets.
                same = seen.setdefault((kind, pct, year), [])
                prev = next(
                    (t for t in same if not (scopes and t.scopes) or set(scopes) & set(t.scopes)),
                    None,
                )
                if prev:
                    if prev.base_year is None:
                        prev.base_year = base
                    continue
                t = Target(
                    type=kind,
                    scopes=scopes,
                    target_pct=pct,
                    base_year=base,
                    target_year=year,
                    intensity=intensity,
                    text=s[:400],
                    page=page.number,
                )
                same.append(t)
                targets.append(t)
    return targets
