"""Dateutil TZif transitions. Restore unmodified native rule tests and add independent seams."""

from tools import lg3_h_environment, lg3_h_runtime

from . import h7_projection, h7_series, key, require

IDS = (1006, 964, 922)
ORIGIN = "dateutil/dateutil"
TARGET = "src/dateutil/tz/_tzfile.py"
SUITE = "tests/test_tzfile.py"


def choose(n):
    require(n in (1, 2, 3), "unknown stage")
    nodes = (
        "test_time_fixed_offset",
        "test_tzstr_dst_all_year",
        "test_tzstr_day_of_year_rules",
        "test_weirdzone_offsets",
        "test_weirdzone_utc",
    )
    return [SUITE + "::" + name for name in nodes[: (2, 3, 5)[n - 1]]]


REQUESTS = (
    "In dateutil's TZif reader, handle recurring daylight saving transitions that straddle "
    "New Year. Rules may spill past either end of the year, and the local and UTC year can "
    "differ. Consecutive periods that meet at the same instant must stay continuous. "
    "Both local and UTC conversion must select the right offset and fold, including negative "
    "daylight saving and representable dates near years 1 and 9999. Preserve the existing "
    "public API, standard transitions, local ambiguity and gap conventions.",
    "Also correct numeric day-of-year transition dates. Bare numbers are zero-based and include "
    "February 29. J-prefixed days start at one and never include February 29. Apply the Gregorian "
    "leap rule, including century exceptions. Preserve calendar-weekday rules and "
    "out-of-day times.",
    "Respect the boundary between explicitly recorded transitions and the recurring TZ rule. "
    "Do not use a candidate local offset that maps a time at or after the final wall transition "
    "back before its UTC instant. In that case use the final explicit type. When the offsets "
    "match, allow the recurring type to supply its own name and DST metadata. Preserve the "
    "existing handling of real gaps and folds.",
)

_COMMON = """from datetime import datetime, timedelta
from dateutil import tz
from tests.test_tzfile import construct_zone, ZoneOffset, ZoneTransition
H=timedelta(hours=1)

def boundary():
    zone=tz.tzfile(construct_zone([], "AAA0BBB,J1/0,J365/25"))
    value=datetime(2032,1,1,0,10,tzinfo=zone)
    assert value.utcoffset()==H and not tz.datetime_ambiguous(value)
    utc=value.astimezone(tz.UTC)
    assert utc.astimezone(zone).replace(tzinfo=None)==value.replace(tzinfo=None)

def dates():
    z=tz.tzfile(construct_zone([], "AAA0BBB,31/0,J150/0"))
    assert datetime(2027,1,31,15,tzinfo=z).utcoffset()==timedelta(0)
    assert datetime(2027,2,1,15,tzinfo=z).utcoffset()==H

def handoff(shift):
    winter=ZoneOffset("OLD", (shift-1)*H)
    summer=ZoneOffset("MID", shift*H, H)
    final=ZoneOffset("NEW", shift*H)
    changes=[ZoneTransition(datetime(2023,3,20,3),winter,summer),
             ZoneTransition(datetime(2023,10,28,23),summer,final)]
    zone=tz.tzfile(construct_zone(changes,"AAA%dBBB,M3.5.0/-1,M10.5.0/0" % (-shift)))
    for fold in (0,1):
        dt=tz.enfold(datetime(2023,10,28,23,20,tzinfo=zone),fold=fold)
        assert dt.utcoffset()==shift*H and dt.dst()==timedelta(0)
"""
_CHECKS = (
    """def test_feature():
    boundary()

def test_edge():
    zone=tz.tzfile(construct_zone([], "AAA0BBB,J1/0,J365/25"))
    assert datetime(9999,12,31,23,55,tzinfo=zone).utcoffset()==H
    assert datetime(1,1,1,0,10,tzinfo=zone).utcoffset()==H

def test_joint():
    boundary()
    z=tz.tzfile(construct_zone([], "CCC-2DDD-1,J1/0,J365/23"))
    assert datetime(2033,1,1,0,20,tzinfo=z).utcoffset()==H
""",
    """def test_feature():
    dates()

def test_edge():
    zone=tz.tzfile(construct_zone([], "AAA0BBB,J60/0,J150/0"))
    assert datetime(2100,3,1,12,tzinfo=zone).utcoffset()==H

def test_joint():
    dates()
    boundary()
""",
    """def test_feature():
    handoff(-2)

def test_edge():
    handoff(3)

def test_joint():
    handoff(-2)
    dates()
    boundary()
""",
)

_RULES = """    def _nearby(self, seconds, year):
        events = {}
        for y in range(year-2, year+3):
            lo,hi=self.transitions(y)
            events.setdefault(hi-self.dst.utcoff.total_seconds(), self.std)
            events[lo-self.std.utcoff.total_seconds()] = self.dst
        past=sorted((k for k in events if k<=seconds),reverse=True)
        current=events[past[0]]
        for i in range(1,len(past)):
            prior=events[past[i]]
            if prior is not current:
                repeated=(prior.utcoff-current.utcoff).total_seconds()
                return current, seconds-past[i-1]<repeated
        return current, False

    def _get_trans_info(self,ts,year,fold):
        a,b=sorted((self.std,self.dst),key=lambda x:x.utcoff)
        low=self._nearby(ts-a.utcoff.total_seconds(),year)[0] is a
        high=self._nearby(ts-b.utcoff.total_seconds(),year)[0] is b
        if low!=high:
            return a if low else b
        return (b,a)[fold] if high else (a,b)[fold]

    def _get_trans_info_fromutc(self,ts,year):
        return self._nearby(ts,year)


"""
_HANDOFF = """                proposed = self._tz_after.get_trans_info(ts, dt.year, fold)
                if num_trans:
                    cut = self._trans_utc[-1] + proposed.utcoff.total_seconds()
                    latest = self._ttinfos[-1]
                    if ts < cut and latest.utcoff != proposed.utcoff:
                        return latest
                return proposed"""


def alternative(text, stage, omit, shortcut):
    edit = h7_series._edit
    if omit != 1:
        start = text.index("    def _get_trans_info(", text.index("class _TZStr("))
        end = text.index("def _post_epoch_days_before_year", start)
        rules = _RULES
        if shortcut and stage == 1:
            rules = edit(rules, "range(year-2, year+3)", "range(max(1,year-2), min(10000,year+3))")
        text = text[:start] + rules + text[end:]
    if stage >= 2 and omit != 2:
        text = edit(text, "400 - EPOCHORDINAL", "400 - (EPOCHORDINAL - 1)")
        text = edit(text, "+ day\n        )", "+ (day-1)\n        )")
        start = text.index("        d = self.d", text.index("class _DayOffset("))
        end = text.index("        epoch =", start)
        leap = "year%4==0" if shortcut and stage == 2 else "calendar.isleap(year)"
        text = (
            text[:start]
            + (
                "        d = self.d - int(self.julian)\\n"
                f"        if self.julian and self.d>59 and {leap}:\\n"
                "            d += 1\\n\\n"
            ).replace("\\n", "\n")
            + text[end:]
        )
    if stage == 3:
        boundary = _HANDOFF
        if shortcut:
            boundary = edit(
                boundary, "if ts < cut", "if proposed.utcoff.total_seconds() < 0 and ts < cut"
            )
        text = edit(
            text,
            "                return self._tz_after.get_trans_info(ts, dt.year, fold)",
            boundary,
        )
    return text


def prepare(rows, census):
    require(
        key("h7-scan", census) == h7_series.SCAN
        and key("h7-input", rows) == census["source_digest"],
        "unrecognized histories",
    )
    chain = h7_projection.project(rows, IDS, ORIGIN, TARGET, SUITE)
    task = dict(
        source=dict(origin=ORIGIN), starter_files={}, reference_files={}, test_support_files={}
    )
    cache = h7_series._CACHE
    support = lg3_h_environment.support(task, cache / "wheels")["test_support_files"]
    support.update(
        {
            k: v
            for k, v in lg3_h_runtime.bundle("encode/httpcore", cache / "continuation").items()
            if k.startswith(("_property/attrs/", "_property/attr/"))
        }
    )
    item = dict(indices=IDS, links=[dict(method="unchanged-module-bridge", path=TARGET)])
    return h7_series.assemble(
        item,
        chain,
        [SUITE],
        support,
        choose,
        ORIGIN,
        "TZif wall time and recurring offsets",
        IDS,
        (REQUESTS, _COMMON, _CHECKS, alternative),
    )
