"""Local structural alignment of extracted contract text."""
from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
import re


NUMBER = re.compile(r"^(\d+(?:\.\d+)+|\d+(?=[.)]))[.)]?\s+(.+)$")
ANNEX = re.compile(r"^приложение\s*(?:№|N)?\s*(\d+)\b", re.I)
DAYS = re.compile(r"\b(\d{1,6})\s+(?:(рабочих|банковских|календарных)\s+)?(?:дней|дня|день)\b", re.I)


@dataclass(frozen=True)
class Block:
    text: str
    body: str
    number: str
    annex: str
    kind: str

    @property
    def key(self):
        if self.kind == "table":
            cells = self.body.split("|")
            return next((c.strip() for c in cells if c.strip() and not c.strip().isdigit()), self.body)
        return self.body


def blocks(text):
    result = []
    annex = ""
    for raw in text.splitlines():
        raw = re.sub(r"\s*\[(?:Непринятая правка|Комментарий) Word[^\]]*\]", "", raw)
        line = " ".join(raw.split())
        if not line:
            continue
        heading = ANNEX.match(line)
        if heading:
            annex = heading[1]
            result.append(Block(line, line, "", annex, "annex"))
        elif "|" in line:
            result.append(Block(line, re.sub(r"\s*\|\s*", "|", line), "", annex, "table"))
        elif (match := NUMBER.match(line)) and not re.match(r"^\d{1,2}\.\d{1,2}\.\d{4}\b", line):
            result.append(Block(line, match[2], match[1], annex, "clause"))
        elif (result and result[-1].kind in ("clause", "paragraph")
              and not result[-1].body.endswith((".", "!", "?", ";", ":"))
              and (line[0].islower() or line[0].isdigit())):
            prev = result[-1]
            result[-1] = Block(prev.text + " " + line, prev.body + " " + line,
                               prev.number, prev.annex, prev.kind)
        else:
            result.append(Block(line, line, "", annex, "paragraph"))
    return result


@dataclass(frozen=True)
class Change:
    old: str
    new: str
    moved: bool = False
    renumbered: bool = False
    days: tuple = ()
    annex: str = ""

    def label(self, english=False):
        tags = []
        if self.annex:
            tags.append(("Annex " if english else "Приложение №") + self.annex)
        if self.moved:
            tags.append("Moved" if english else "Перенос")
        if self.renumbered:
            tags.append("Renumbered" if english else "Перенумерация")
        if self.days:
            a, b = self.days
            title = "Payment term (days)" if english else "Срок оплаты (дни)"
            tags.append(f"{title}  {a} → {b} ({b-a:+d})")
        return "  ·  ".join(tags)


def payment_days(a, b):
    values = []
    for block in (a, b):
        if not re.search(r"\b(?:оплат\w*|плат[её]ж\w*)\b", block.body, re.I):
            return ()
        if re.search(r"(?<!после\s)(?<!момента\s)\b(?:поставк|гаранти|при[её]мк|штраф|неустойк)\w*[^.!?]{0,45}\d+\s+дн", block.body, re.I):
            return ()
        matches = DAYS.findall(block.body.lower())
        if len(matches) != 1:
            return ()
        values.append(matches[0])
    if values[0][1] != values[1][1]:
        return ()
    x, y = (int(v[0]) for v in values)
    return (x, y) if x != y else ()


def subject(block):
    """Avoid pairing unrelated deadlines solely because dates and boilerplate match."""
    match = re.search(r"\b(?:срок\s+)?(оплат|поставк|гарант|неустойк|арендн|аванс|подсудност)\w*", block.key, re.I)
    return match[1].lower() if match else None


def align(a, b):
    """Reserve exact matches before considering changed text within each scope."""
    exact = defaultdict(dict)
    by_word = defaultdict(list)
    for j, block in enumerate(b):
        scope = block.annex, block.kind
        exact[scope, block.body][j] = None
        if block.kind == "table":
            by_word[scope, block.key].append(j)
            continue
        for word in set(re.findall(r"[^\W\d_]+", block.key.lower())):
            by_word[scope, word].append(j)
    pairs = {}
    used = set()
    # Reserve matching numbers before consuming duplicate wording elsewhere.
    for require_number in (True, False):
        for i, block in enumerate(a):
            if i in pairs:
                continue
            matches = exact[(block.annex, block.kind), block.body]
            j = next((k for k in matches if not require_number or b[k].number == block.number), None)
            if j is not None:
                del matches[j]
                pairs[i] = j
                used.add(j)

    subjects = [subject(block) for block in b]
    candidates = []
    for i, x in enumerate(a):
        if i in pairs:
            continue
        scope = x.annex, x.kind
        words = set(re.findall(r"[^\W\d_]+", x.key.lower()))
        if x.kind == "table":
            words = {x.key}
        topic = subject(x)
        options = {j for word in words for j in by_word[scope, word] if j not in used}
        for j in options:
            y = b[j]
            same_id = bool(x.number and x.number == y.number)
            if topic and subjects[j] and topic != subjects[j]:
                continue
            # Match rows by their identifying cell, not by the numeric values.
            if x.kind == "table":
                score = 1.0
            else:
                score = SequenceMatcher(None, x.key.lower(), y.key.lower()).ratio()
            if score >= (0.55 if same_id else 0.70):
                candidates.append((score + 0.08 * same_id, -abs(i-j), i, j))
    for _, _, i, j in sorted(candidates, reverse=True):
        if i not in pairs and j not in used:
            pairs[i] = j
            used.add(j)

    # Second pass: match blocks across renumbered annexes (e.g. Annex 1 -> Annex 2).
    cross_candidates = []
    for i, x in enumerate(a):
        if i in pairs or not x.annex:
            continue
        for j, y in enumerate(b):
            if j in used or not y.annex or y.kind != x.kind or y.annex == x.annex:
                continue
            if x.kind == "table":
                score = 1.0 if x.key == y.key else 0.0
            else:
                score = SequenceMatcher(None, x.key.lower(), y.key.lower()).ratio()
            if score >= 0.78:
                cross_candidates.append((score, -abs(i - j), i, j))
    for _, _, i, j in sorted(cross_candidates, reverse=True):
        if i not in pairs and j not in used:
            pairs[i] = j
            used.add(j)
    return pairs


def compare_blocks(before, after):
    a, b = blocks(before), blocks(after)
    pairs = align(a, b)
    # An unchanged clause is a stronger reference than a rewritten one.
    # Mark crossings only against equally or more stable matches.
    ranks = {i: 0 if a[i].body != b[j].body else 1 + int(a[i].number == b[j].number)
             for i, j in pairs.items()}
    moved_indices = set()
    for rank in set(ranks.values()):
        high, low = -1, len(b)
        for i in range(len(a)):
            if ranks.get(i, -1) >= rank:
                if ranks[i] == rank and pairs[i] < high:
                    moved_indices.add(i)
                high = max(high, pairs[i])
        for i in reversed(range(len(a))):
            if ranks.get(i, -1) >= rank:
                if ranks[i] == rank and pairs[i] > low:
                    moved_indices.add(i)
                low = min(low, pairs[i])
    changes = []
    for i, x in enumerate(a):
        if i not in pairs:
            changes.append(Change(x.text, "", annex=x.annex))
            continue
        j = pairs[i]
        y = b[j]
        moved = i in moved_indices
        annex_changed = x.annex != y.annex
        renumbered = (x.number != y.number) or annex_changed
        annex_label = f"{x.annex}→{y.annex}" if annex_changed else x.annex
        if x.body != y.body or renumbered or moved:
            changes.append(Change(x.text, y.text, moved, renumbered,
                                  payment_days(x, y), annex_label))
    used = set(pairs.values())
    changes.extend(Change("", y.text, annex=y.annex) for j, y in enumerate(b) if j not in used)
    return changes
