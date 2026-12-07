"""Source timezone metadata and non-mutating event chronology."""

from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from functools import lru_cache
from itertools import groupby
from math import isfinite
from operator import itemgetter
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

EPOCH_UNITS = {"epoch_s": 1, "epoch_seconds": 1, "epoch_ms": 10**3,
               "epoch_us": 10**6, "epoch_ns": 10**9}
LEGACY_ZONE_MARKERS = {"assumed_utc", "dd_timezone", "from_value", "unknown", "conflicting"}
EPOCH = datetime(1970, 1, 1)
FRACTIONAL_SECOND = re.compile(r"^[^Tt ]+[Tt ]\d{2}:?\d{2}:?\d{2}[.,](\d+)")
OFFSET = r"(?:(?:UTC|GMT))?([+-])(\d{2})(?::?(\d{2}))?"
ZONE_ID = re.compile(r"[A-Za-z][A-Za-z0-9_+\-]*(?:/[A-Za-z0-9_+\-]+)*", re.ASCII)
ORDERABLE_ISO = re.compile(
    r"(?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})"
    r"(?:(?P<separator>[ Tt])(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]"
    r"(?P<fraction>\.[0-9]+)?(?P<offset>Z|[+-][0-9]{2}(?::?[0-9]{2})?)?)?"
)


def documented_timezone(record):
    """PURPOSE: Read structured source timezone metadata. INPUT: DD record. OUTPUT: Valid zone ID, offset, or None."""
    zones = {value.strip() for field in ("timezone", "time_zone")
             if isinstance(value := record.get(field), str) and as_timezone(value)}
    if len(zones) == 1:
        return zones.pop()
    if zones and all(as_timezone(value) == timezone.utc for value in zones):
        return "UTC"
    return None


def binding_timezone(binding):
    """PURPOSE: Suppress obsolete timezone assumptions from saved ES/EEG.
    INPUT: Clock binding with optional original timezone marker. OUTPUT: Documented zone or None.
    """
    zone = documented_timezone(binding)
    native = binding.get("native_timezone")
    if isinstance(native, str) and native.casefold() in LEGACY_ZONE_MARKERS and as_timezone(zone) == timezone.utc:
        return None
    return zone


def as_timezone(value):
    """PURPOSE: Resolve a structured timezone token. INPUT: Source value. OUTPUT: tzinfo or None."""
    if not isinstance(value, str) or len(value) > 255:
        return None
    return _resolve_timezone(value.strip())


@lru_cache(maxsize=128)
def _resolve_timezone(value):
    """PURPOSE: Check a scalar clock zone against offset rules or the IANA database.
    INPUT: Trimmed token. OUTPUT: Fixed offset, named zone, or None for unknown and invalid metadata.
    """
    if value.upper() in {"Z", "UTC", "GMT"}:
        return timezone.utc
    match = re.fullmatch(OFFSET, value, re.I | re.ASCII)
    if match:
        sign, hours, minutes = match.groups()
        hours, minutes = int(hours), int(minutes or 0)
        if hours < 24 and minutes < 60:
            return timezone(timedelta(minutes=(hours * 60 + minutes) * (1 if sign == "+" else -1)))
        return None
    if not ZONE_ID.fullmatch(value) or value in {"localtime", "posixrules"}:
        return None
    try:
        return ZoneInfo(value)
    except (OSError, ZoneInfoNotFoundError, ValueError):
        return None


def iso_clock(text):
    """PURPOSE: Parse an ISO-like clock without discarding extra fractional digits.
    INPUT: Clock text. OUTPUT: Parsed datetime plus exact fractional second.
    """
    text = text.strip()
    if (iso := ORDERABLE_ISO.fullmatch(text)) and iso["offset"] and as_timezone(iso["offset"]) is None:
        raise ValueError("Invalid timestamp offset")
    parsed = datetime.fromisoformat(text)
    match = FRACTIONAL_SECOND.search(text)
    fraction = Fraction("0." + match[1]) if match else Fraction(parsed.microsecond, 10**6)
    return parsed.replace(microsecond=0), fraction


def localize(parsed, zone):
    """PURPOSE: Attach documented zone only for an unambiguous local wall clock.
    INPUT: Naive datetime and tzinfo. OUTPUT: Aware datetime or None for a gap or fold.
    """
    if not isinstance(zone, ZoneInfo):
        return parsed.replace(tzinfo=zone)
    instants = {candidate.astimezone(timezone.utc) for fold in (0, 1)
                if (candidate := parsed.replace(tzinfo=zone, fold=fold)).astimezone(timezone.utc)
                .astimezone(zone).replace(tzinfo=None) == parsed}
    return next(iter(instants)) if len(instants) == 1 else None


def date_only(value):
    """PURPOSE: Recognize a calendar day without filling in a clock.
    INPUT: Raw clock text. OUTPUT: True for an ISO calendar date with no time of day.
    """
    return bool(re.fullmatch(r"[0-9]{4}(?:-[0-9]{2}-[0-9]{2}|[0-9]{4})", value))


def comparison_encoding(binding):
    """PURPOSE: Read the clock encoding actually used for ordering.
    INPUT: ESpec clock with profile evidence or a legacy clock with its recorded format.
    OUTPUT: An applicable encoding or None. Optional display formats never change the selected source.
    """
    kind = binding.get("kind")
    split = {"date_clock": "text", "date_compact_clock": "compact_hhmmss",
             "compact_date_seconds": "seconds_since_midnight"}
    if kind in split:
        return "seconds_since_midnight" if binding.get("seconds_column") else split[kind]
    if kind in EPOCH_UNITS:
        return kind
    observed = binding.get("comparison_format", binding.get("detected_format") or binding.get("format"))
    return observed if observed in EPOCH_UNITS or observed == "compact" else None


def timestamp_order(value, zone=None, encoding=None, *, day=None, clock=None, source_precision=False):
    """PURPOSE: Sort comparable instants without modifying the exported timestamp.
    INPUT: Raw clock, optional zone/encoding/components and Method precision mode.
    OUTPUT: Domain-ranked key. Source precision keeps fractional split seconds and offset components for Method order.
    """
    if value is None or value == "":
        return (3, "", "")
    try:
        if encoding in EPOCH_UNITS:
            return (0, "", Fraction(str(value)) / EPOCH_UNITS[encoding])
        if day is not None and clock is not None:
            day = str(day)
            if len(day) == 8 and day.isdecimal():
                day = f"{day[:4]}-{day[4:6]}-{day[6:]}"
            clock = str(clock)
            if encoding == "seconds_since_midnight":
                midnight, _ = iso_clock(day)
                seconds = Fraction(clock) if source_precision else int(clock)
                whole_seconds = int(seconds)
                parsed = midnight + timedelta(seconds=whole_seconds)
                fraction = seconds - whole_seconds
            else:
                if encoding == "compact_hhmmss":
                    clock = f"{clock[:2]}:{clock[2:4]}:{clock[4:]}"
                parsed, fraction = iso_clock(f"{day}T{clock}")
        else:
            text = str(value).strip()
            if encoding == "compact" and len(text) == 8 and text.isdecimal():
                text = f"{text[:4]}-{text[4:6]}-{text[6:]}"
            if source_precision and date_only(text):
                return (2, "", str(value))
            parsed, fraction = iso_clock(text)
        if parsed.tzinfo is None and (known := as_timezone(zone)):
            aware = localize(parsed, known)
            if aware is None:
                return (2, str(zone), str(value))
            parsed = aware
        if parsed.tzinfo is not None:
            delta = parsed.astimezone(timezone.utc).replace(tzinfo=None) - EPOCH
            if source_precision:
                fraction += Fraction(delta.microseconds, 10**6)
            return (0, "", delta.days * 86400 + delta.seconds + fraction)
        delta = parsed - EPOCH
        return (1, "", delta.days * 86400 + delta.seconds + fraction)
    except (OverflowError, TypeError, ValueError, ZeroDivisionError):
        return (2, "", str(value))


def event_time_order(row):
    """PURPOSE: Read the exported clock contract. INPUT: Event row. OUTPUT: Non-mutating chronology key."""
    return timestamp_order(row.get("occurrence_timestamp", row.get("timestamp")),
                           row.get("timestamp_timezone"),
                           row.get("timestamp_clock_encoding") or row.get("timestamp_kind"),
                           day=row.get("timestamp_day"), clock=row.get("timestamp_clock"),
                           source_precision=True)


@lru_cache(maxsize=512)
def _valid_iso_day(value):
    """PURPOSE: Screen ISO date components for raw ordering. INPUT: YYYY-MM-DD text. OUTPUT: Calendar validity."""
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def storage_order_signature(row):
    """PURPOSE: Prove raw timestamp order for one clock representation.
    INPUT: A compiled log row. OUTPUT: Comparable encoding and its time domain, or None for internal comparison.
    """
    value = row.get("occurrence_timestamp", row.get("timestamp"))
    encoding = row.get("timestamp_clock_encoding") or row.get("timestamp_kind")
    if encoding in EPOCH_UNITS:
        # SQLite numerically orders its integer and real storage classes together.
        if type(value) in (int, float) and isfinite(value):
            return ("epoch", EPOCH_UNITS[encoding]), "absolute"
        return None
    if row.get("timestamp_day") is not None or row.get("timestamp_clock") is not None or not isinstance(value, str):
        return None
    match = ORDERABLE_ISO.fullmatch(value)
    if not match or not _valid_iso_day(match["day"]):
        return None
    offset = match["offset"]
    zone = as_timezone(offset or row.get("timestamp_timezone"))
    if offset and zone is None:
        return None
    shape = ("iso", match["separator"], len(match["fraction"] or ""), offset, zone)
    # Uniform named local clocks have a wall-time order without resolving UTC instants or DST folds.
    return shape, "absolute" if isinstance(zone, timezone) else "wall_clock_only"


def source_order_domain(rows):
    """PURPOSE: Check one Case for homogeneous raw order.
    INPUT: Compiled event rows. OUTPUT: Absolute or wall-clock ordering basis, or None for comparison keys.
    """
    profiles = {storage_order_signature(row) for row in rows}
    if len(profiles) == 1 and None not in profiles:
        return profiles.pop()[1]
    return None


def order_extracted_events(rows):
    """PURPOSE: Retain raw SQL order when it is valid and compare mixed clocks only as needed.
    INPUT: Compiler rows ordered by case_id, raw timestamp and event_id.
    OUTPUT: Ordered rows and per-case chronology diagnostics. All row values and types are unchanged.
    """
    ordered = []
    diagnostics = {"source_value_cases": 0, "comparison_key_cases": 0,
                   "wall_clock_only_cases": 0, "incomparable_cases": 0}
    for _, group in groupby(rows, key=itemgetter("case_id")):
        case = list(group)
        if domain := source_order_domain(case):
            diagnostics["source_value_cases"] += 1
            diagnostics["wall_clock_only_cases"] += int(domain == "wall_clock_only")
            ordered.extend(case)
            continue
        diagnostics["comparison_key_cases"] += 1
        keyed = [(event_time_order(row), row) for row in case]
        domains = {key[:2] for key, _ in keyed}
        if len(domains) != 1 or any(rank >= 2 for rank, _ in domains):
            diagnostics["incomparable_cases"] += 1
            ordered.extend(case)
            continue
        if (1, "") in domains:
            diagnostics["wall_clock_only_cases"] += 1
        keyed.sort(key=lambda item: (item[0], item[1]["event_id"]))
        ordered.extend(row for _, row in keyed)
    return ordered, diagnostics
