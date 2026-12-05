"""The finite registry of semantic patterns guided authoring can build.

A pattern fixes everything mathematical: the unknown target, the givens with
their units and parameter domains, the relation, the marking steps and, for
multiple choice, three distractors that each model a common error. The model
only chooses a pattern and names its item; code renders the question and
computes every value. A brief no pattern fits is never bent to one: the
examiner is asked to revise it or choose a supported structure.

Several patterns of one ``concept`` solve one relation for different targets
(speed, distance). They are different tasks, but the concept is the unit of
independent mathematical content and is counted once.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Spec:
    """The mathematics of one question, before the model's setting sentence is added.

    ``forward`` marks a target computed from the givens: ``answer`` is then an
    unused placeholder and ``computed`` ends with the hidden value ``z`` that
    holds the target's expression, the form ``service.forward`` recognises.
    """
    answer: dict
    givens: list[dict]
    computed: list[dict]
    relation: str
    facts_ms: str
    facts_en: str
    steps: list[tuple[str, str, str]]  # expression, Malay label, English label; the last computes the answer
    distractors: list[tuple[str, str, str]]  # expression, Malay error, English error


@dataclass(frozen=True)
class Pattern:
    id: str
    objective_id: str
    concept: str
    structure: str  # what the examiner's brief must ask for, in English
    role: str  # what the item noun names
    situation: str  # what the setting sentence may describe
    plural: bool  # the item count is unknown, so a setting about exactly one item is wrong
    build: Callable[[str, str], Spec]


def _value(name: str, low: int, high: int, unit: str | None, ms: str, en: str, step: int = 1) -> dict:
    return {"name": name, "min": low, "max": high, "step": step, "unit": unit, "label_ms": ms, "label_en": en}


def _total(name: str, expression: str, unit: str, ms: str, en: str, shown: bool = True) -> dict:
    return {"name": name, "expression": expression, "unit": unit, "label_ms": ms, "label_en": en, "shown": shown}


def _forward(expression: str, unit: str | None, ms: str, en: str) -> tuple[dict, dict, str]:
    """The placeholder answer, the hidden computed value and the relation of a target computed from the givens."""
    return _value("x", 1, 1, unit, ms, en), _total("z", expression, unit or "RM", ms, en, shown=False), f"z = {expression}"


def _linear_count(ms: str, en: str) -> Spec:
    return Spec(
        _value("n", 12, 20, None, f"bilangan {ms}", "number of items"),
        [_value("p", 2, 9, "RM", f"harga seunit {ms}", f"price per {en}"), _value("f", 30, 45, "RM", "caj tetap", "fixed charge")],
        [_total("r", "p*n + f", "RM", "jumlah bayaran", "total payment")], "r = p*n + f",
        "Harga setiap item ialah RM{p}, dan caj tetap ialah RM{f}. Jumlah bayaran ialah RM{r}.",
        "Each item costs RM{p}, and the fixed charge is RM{f}. The total payment is RM{r}.",
        [("r - f", "jumlah harga semua item", "total cost of the items"), ("(r - f)/p", "mengira jawapan", "calculate the answer")],
        [("r - f", "tidak membahagi dengan harga seunit", "did not divide by the price per item"),
         ("r/p", "lupa menolak caj tetap", "forgot to subtract the fixed charge"),
         ("(r + f)/p", "menambah caj tetap bukannya menolak", "added the fixed charge instead of subtracting it")])


def _linear_rate(ms: str, en: str) -> Spec:
    return Spec(
        _value("p", 2, 9, "RM", f"harga seunit {ms}", f"price per {en}"),
        [_value("n", 10, 19, None, f"bilangan {ms}", "number of items"), _value("f", 10, 40, "RM", "caj tetap", "fixed charge", step=2)],
        [_total("r", "p*n + f", "RM", "jumlah bayaran", "total payment")], "r = p*n + f",
        "Seorang pelanggan membeli {n} item dan membayar caj tetap RM{f}. Jumlah bayaran ialah RM{r}.",
        "A customer buys {n} items and pays a fixed charge of RM{f}. The total payment is RM{r}.",
        [("r - f", "jumlah harga semua item", "total cost of the items"), ("(r - f)/n", "mengira jawapan", "calculate the answer")],
        [("r - f", "tidak membahagi dengan bilangan item", "did not divide by the number of items"),
         ("r/n", "lupa menolak caj tetap", "forgot to subtract the fixed charge"),
         ("(r + f)/n", "menambah caj tetap bukannya menolak", "added the fixed charge instead of subtracting it")])


def _variation_price(ms: str, en: str) -> Spec:
    return Spec(
        _value("k", 2, 9, "RM", f"harga seunit {ms}", f"price per {en}"),
        [_value("p", 10, 20, None, f"bilangan {ms}", "number of items")],
        [_total("r", "k*p", "RM", "jumlah harga", "total cost")], "r = k*p",
        "Harga {p} item ialah RM{r}.", "The cost of {p} items is RM{r}.",
        [("r/p", "mengira jawapan", "calculate the answer")],
        [("r*p", "mendarab bukannya membahagi", "multiplied instead of dividing"),
         ("r - p", "menolak bilangan item daripada jumlah harga", "subtracted the number of items from the total cost"),
         ("r + p", "menambah bilangan item kepada jumlah harga", "added the number of items to the total cost")])


def _variation_direct(ms: str, en: str) -> Spec:
    answer, hidden, relation = _forward("c*q2/q1", "RM", "kos pembelian kedua", "cost of the second purchase")
    return Spec(
        answer,
        [_value("q1", 2, 9, None, "bilangan item pembelian pertama", "number of items in the first purchase"),
         _value("c", 12, 96, "RM", "kos pembelian pertama", "cost of the first purchase", step=6),
         _value("q2", 10, 18, None, "bilangan item pembelian kedua", "number of items in the second purchase")],
        [hidden], relation,
        "Kos berubah secara langsung dengan bilangan item. Kos {q1} item ialah RM{c}, dan pembelian kedua mempunyai {q2} item.",
        "The cost varies directly as the number of items. {q1} items cost RM{c}, and the second purchase has {q2} items.",
        [("c*q2/q1", "mengira jawapan", "calculate the answer")],
        [("c*q2", "tidak membahagi dengan bilangan item pertama", "did not divide by the number of items in the first purchase"),
         ("c + q2 - q1", "menggunakan penambahan bukannya kadaran", "used addition instead of proportion"),
         ("c*q1/q2", "menterbalikkan nisbah", "inverted the ratio")])


def _variation_inverse(ms: str, en: str) -> Spec:
    answer, hidden, relation = _forward("w1*d/w2", "h", "masa yang diperlukan oleh pasukan kedua", "time the second team needs")
    return Spec(
        answer,
        [_value("w1", 2, 5, None, "bilangan pekerja pasukan pertama", "number of workers in the first team"),
         _value("d", 40, 80, "h", "masa yang diambil oleh pasukan pertama", "time taken by the first team", step=4),
         _value("w2", 6, 10, None, "bilangan pekerja pasukan kedua", "number of workers in the second team")],
        [hidden], relation,
        "Lebih ramai pekerja bermakna masa yang lebih singkat. Satu pasukan {w1} pekerja memerlukan {d} jam, dan pasukan kedua seramai {w2} pekerja melakukan kerja yang sama.",
        "More workers means less time. A team of {w1} workers needs {d} hours, and a second team of {w2} workers does the same job.",
        [("w1*d", "jumlah kerja dalam jam seorang pekerja", "total work in worker-hours"), ("w1*d/w2", "mengira jawapan", "calculate the answer")],
        [("w1*d*w2", "mendarab dengan bilangan pekerja kedua bukannya membahagi", "multiplied by the second number of workers instead of dividing"),
         ("d*w2/w1", "menganggap ubahan sebagai langsung", "treated the variation as direct"),
         ("w1*d - w2", "menolak bilangan pekerja daripada jumlah kerja", "subtracted the number of workers from the total work")])


def _discount_price(ms: str, en: str) -> Spec:
    answer, hidden, relation = _forward("p*(100 - d)/100", "RM", f"jumlah yang perlu dibayar untuk {ms}", f"amount to pay for the {en}")
    return Spec(
        answer,
        [_value("p", 100, 500, "RM", f"harga tertera {ms}", f"marked price of the {en}", step=20), _value("d", 5, 40, "percent", "kadar diskaun", "discount rate", step=5)],
        [hidden], relation,
        "Harga yang tertera ialah RM{p}, dan kedai mengurangkannya sebanyak {d}%.", "The marked price is RM{p}, and the shop reduces it by {d}%.",
        [("p*d/100", "jumlah diskaun", "amount of the discount"), ("p - p*d/100", "mengira jawapan", "calculate the answer")],
        [("p*d/100", "memberikan jumlah diskaun, bukan harga yang dibayar", "gave the amount of the discount, not the price paid"),
         ("p - d", "menolak peratus sebagai ringgit", "subtracted the percentage as ringgit"),
         ("p*(100 + d)/100", "menambah diskaun bukannya menolak", "added the discount instead of subtracting it")])


def _discount_rate(ms: str, en: str) -> Spec:
    return Spec(
        _value("d", 5, 40, "percent", "kadar diskaun", "discount rate", step=5),
        [_value("p", 100, 400, "RM", f"harga asal {ms}", f"original price of the {en}", step=20)],
        [_total("s", "p*(100 - d)/100", "RM", "harga yang dibayar", "price paid")], "s = p*(100 - d)/100",
        "Harga asal ialah RM{p}, dan harga yang dibayar selepas diskaun ialah RM{s}.",
        "The original price is RM{p}, and the price paid after the discount is RM{s}.",
        [("p - s", "jumlah diskaun", "amount of the discount"), ("(p - s)*100/p", "mengira jawapan", "calculate the answer")],
        [("p - s", "memberikan jumlah diskaun dalam ringgit, bukan peratus", "gave the discount in ringgit, not as a percentage"),
         ("s*100/p", "menggunakan harga yang dibayar sebagai peratus diskaun", "gave the price paid as a percentage of the original price"),
         ("100 - (p - s)", "menolak diskaun dalam ringgit daripada 100", "subtracted the discount in ringgit from 100")])


def _sales_tax(ms: str, en: str) -> Spec:
    answer, hidden, relation = _forward("p*(100 + t)/100", "RM", f"jumlah bayaran {ms} termasuk cukai", f"total payment for the {en} including tax")
    return Spec(
        answer,
        [_value("p", 100, 1000, "RM", f"harga {ms} sebelum cukai", f"price of the {en} before tax", step=50), _value("t", 5, 15, "percent", "kadar cukai jualan", "sales tax rate")],
        [hidden], relation,
        "Harga sebelum cukai ialah RM{p}, dan cukai jualan sebanyak {t}% dikenakan.", "The price before tax is RM{p}, and sales tax of {t}% is charged.",
        [("p*t/100", "jumlah cukai", "amount of the tax"), ("p + p*t/100", "mengira jawapan", "calculate the answer")],
        [("p*t/100", "memberikan jumlah cukai sahaja", "gave the amount of the tax only"),
         ("p + t", "menambah peratus sebagai ringgit", "added the percentage as ringgit"),
         ("p*(100 - t)/100", "menolak cukai bukannya menambah", "subtracted the tax instead of adding it")])


def _simple_interest(ms: str, en: str) -> Spec:
    answer, hidden, relation = _forward("p*r*t/100", "RM", "faedah ringkas yang diperoleh", "simple interest earned")
    return Spec(
        answer,
        [_value("p", 1000, 5000, "RM", "jumlah simpanan", "amount saved", step=500), _value("r", 2, 6, "percent", "kadar faedah setahun", "interest rate per year"),
         _value("t", 2, 5, None, "bilangan tahun", "number of years")],
        [hidden], relation,
        "RM{p} didepositkan dalam satu pelan pada kadar {r}% setahun, dan wang itu kekal selama {t} tahun tanpa pengkompaunan.",
        "RM{p} is deposited in a plan at {r}% a year, and the money stays for {t} years with no compounding.",
        [("p*r/100", "faedah untuk satu tahun", "interest for one year"), ("p*r*t/100", "mengira jawapan", "calculate the answer")],
        [("p*r/100", "mengira faedah untuk satu tahun sahaja", "found the interest for one year only"),
         ("p*r*t", "lupa membahagi dengan 100", "forgot to divide by 100"),
         ("p + p*r*t/100", "memberikan jumlah akhir, bukan faedah", "gave the final amount, not the interest")])


def _speed_find(ms: str, en: str) -> Spec:
    return Spec(
        _value("v", 40, 120, "km/h", f"laju purata {ms}", f"average speed of the {en}", step=5),
        [_value("t", 2, 6, "h", "masa perjalanan", "journey time")],
        [_total("d", "v*t", "km", "jarak perjalanan", "distance travelled")], "d = v*t",
        "Perjalanan itu mengambil masa {t} jam, dan jarak yang dilalui ialah {d} km.",
        "The journey takes {t} hours, and the distance travelled is {d} km.",
        [("d/t", "mengira jawapan", "calculate the answer")],
        [("d*t", "mendarab jarak dengan masa", "multiplied the distance by the time"),
         ("d - t", "menolak masa daripada jarak", "subtracted the time from the distance"),
         ("d + t", "menambah masa kepada jarak", "added the time to the distance")])


def _time_find(ms: str, en: str) -> Spec:
    return Spec(
        _value("t", 2, 8, "h", "masa perjalanan", f"journey time of the {en}"),
        [_value("v", 40, 100, "km/h", f"laju purata {ms}", f"average speed of the {en}", step=10)],
        [_total("d", "v*t", "km", "jarak perjalanan", "distance travelled")], "d = v*t",
        "Laju purata ialah {v} km/j, dan jarak yang dilalui ialah {d} km.",
        "The average speed is {v} km/h, and the distance travelled is {d} km.",
        [("d/v", "mengira jawapan", "calculate the answer")],
        [("d*v", "mendarab jarak dengan laju", "multiplied the distance by the speed"),
         ("d - v", "menolak laju daripada jarak", "subtracted the speed from the distance"),
         ("d + v", "menambah laju kepada jarak", "added the speed to the distance")])


def _distance_find(ms: str, en: str) -> Spec:
    answer, hidden, relation = _forward("v*t", "km", f"jarak keseluruhan yang diliputi oleh {ms}", f"whole distance covered by the {en}")
    return Spec(
        answer,
        [_value("v", 40, 100, "km/h", f"laju purata {ms}", f"average speed of the {en}", step=10), _value("t", 2, 6, "h", "masa perjalanan", "journey time")],
        [hidden], relation,
        "Dalam tempoh {t} jam, laju purata ialah {v} km/j.",
        "Over {t} hours the average speed is {v} km/h.",
        [("v*t", "mengira jawapan", "calculate the answer")],
        [("v + t", "menambah laju dan masa", "added the speed and the time"),
         ("v*t*t", "menggunakan masa dua kali", "used the time twice"),
         ("v/t", "membahagi laju dengan masa", "divided the speed by the time")])


def _average_speed(ms: str, en: str) -> Spec:
    answer, hidden, relation = _forward("(d1 + d2)/(t1 + t2)", "km/h", f"laju purata keseluruhan {ms}", f"overall average speed of the {en}")
    return Spec(
        answer,
        [_value("d1", 120, 300, "km", "jarak bahagian pertama", "distance of the first part", step=20), _value("t1", 2, 4, "h", "masa bahagian pertama", "time of the first part"),
         _value("d2", 110, 290, "km", "jarak bahagian kedua", "distance of the second part", step=20), _value("t2", 2, 4, "h", "masa bahagian kedua", "time of the second part")],
        [hidden], relation,
        "Perjalanan itu mempunyai dua bahagian. Bahagian pertama ialah {d1} km dalam {t1} jam, dan bahagian kedua ialah {d2} km dalam {t2} jam.",
        "The journey has two parts. The first part is {d1} km in {t1} hours, and the second part is {d2} km in {t2} hours.",
        [("d1 + d2", "jumlah jarak", "total distance"), ("t1 + t2", "jumlah masa", "total time"), ("(d1 + d2)/(t1 + t2)", "mengira jawapan", "calculate the answer")],
        [("(d1 + d2)/2", "membahagi jumlah jarak dengan bilangan bahagian", "divided the total distance by the number of parts"),
         ("d1 + d2", "tidak membahagi jumlah jarak dengan jumlah masa", "did not divide the total distance by the total time"),
         ("(d1 + d2) - (t1 + t2)", "menolak jumlah masa daripada jumlah jarak", "subtracted the total time from the total distance")])


PATTERNS: tuple[Pattern, ...] = (
    Pattern("linear_count", "algebra.linear", "fixed-plus-rate", "A fixed charge plus a unit price times an unknown number of items equals the total; ask for the number of items.",
            "the item sold", "a customer pays for several of the named item plus a fixed charge", True, _linear_count),
    Pattern("linear_rate", "algebra.linear", "fixed-plus-rate", "A fixed charge plus an unknown unit price times a known number of items equals the total; ask for the unit price.",
            "the item sold", "a customer pays for several of the named item plus a fixed charge", True, _linear_rate),
    Pattern("variation_price", "relations.variation", "direct-variation", "A total cost varies directly with an item count; ask for the price per item.",
            "the item sold", "the sale of an unspecified number of the named item", True, _variation_price),
    Pattern("variation_direct", "relations.variation", "direct-variation", "The cost of one purchase is known and the cost varies directly as the number of items; ask for the cost of a second purchase.",
            "the item bought", "two purchases of the named item", False, _variation_direct),
    Pattern("variation_inverse", "relations.variation", "inverse-variation", "The time to finish a job varies inversely as the number of workers; ask for the time a second team takes.",
            "the job being done", "a team of workers doing the named job", False, _variation_inverse),
    Pattern("discount_price", "consumer.money", "percentage-change", "An original price and a percentage discount are given; ask for the price paid after the discount.",
            "the goods bought at a discount", "a shop selling the named goods at a discount", False, _discount_price),
    Pattern("discount_rate", "consumer.money", "percentage-change", "An original price and the price paid after a discount are given; ask for the percentage discount.",
            "the goods bought at a discount", "a shop selling the named goods at a discount", False, _discount_rate),
    Pattern("sales_tax", "consumer.money", "percentage-change", "A price before tax and a sales tax rate are given; ask for the total payment including tax.",
            "the goods bought", "a shop selling the named goods with sales tax", False, _sales_tax),
    Pattern("simple_interest", "consumer.money", "simple-interest", "A saved amount, an annual simple interest rate and a number of years are given; ask for the interest earned.",
            "the savings account or plan", "a person saving money with the named account or plan", False, _simple_interest),
    Pattern("speed_find", "measurement.motion", "speed-distance-time", "A distance and a journey time are given; ask for the average speed.",
            "the vehicle or traveller", "a journey made by the named vehicle or traveller", False, _speed_find),
    Pattern("time_find", "measurement.motion", "speed-distance-time", "An average speed and a distance are given; ask for the journey time.",
            "the vehicle or traveller", "a journey made by the named vehicle or traveller", False, _time_find),
    Pattern("distance_find", "measurement.motion", "speed-distance-time", "An average speed and a journey time are given; ask for the distance travelled.",
            "the vehicle or traveller", "a journey made by the named vehicle or traveller", False, _distance_find),
    Pattern("average_speed", "measurement.motion", "average-speed", "The distance and time of two parts of a journey are given; ask for the overall average speed.",
            "the vehicle or traveller", "a two-part journey made by the named vehicle or traveller", False, _average_speed),
)
BY_ID = {p.id: p for p in PATTERNS}
FORMATS = ("numeric", "multiple_choice")


def for_objective(objective_id: str) -> list[Pattern]:
    return [p for p in PATTERNS if p.objective_id == objective_id]


def supported(objective_id: str) -> str:
    """The structures an unsupported brief can be rewritten for, one per line."""
    return "; ".join(f"{p.id}: {p.structure}" for p in for_objective(objective_id))
