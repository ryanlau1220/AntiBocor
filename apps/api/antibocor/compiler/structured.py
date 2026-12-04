"""Synthetic multi-part questions over a table or bar chart, and the paper that uses them.

Every family is an original question written for this demonstration, for
three of the four demonstration objectives. Each asks three parts of two
marks. A part may use the candidate's own answers to earlier parts; the last
part is the answer target. The School network (two batches and one reserve)
makes three papers and no family may be shared, so every objective has the
three families the structured section needs and no spare.
"""
from antibocor.compiler.fixtures import CHUNKS, MARKS, demo_blueprint
from antibocor.domain.expressions import PLACEHOLDER
from antibocor.domain.models import (
    BilingualText, BlueprintContent, BlueprintSection, BlueprintSlot, DataTable, Derived, Label, Parameter, Part, Quantity, QuestionFamily, SourceRef, StructuredFamily,
    TableRow,
)

V, C, M = "relations.variation", "consumer.money", "measurement.motion"
STRUCTURED_MARKS = 6
Text = tuple[str, str]


def _series(prefix: str, count: int, ms: str, en: str, unit: str | None = None) -> dict[str, tuple[str, str, str | None]]:
    return {f"{prefix}{i}": (f"{ms} {i}", f"{en} {i}", unit) for i in range(1, count + 1)}


def _table(display: str, header: Text, columns: list[Text], rows: list[tuple[Text, list[str]]]) -> DataTable:
    return DataTable(display=display, label_header=BilingualText(ms=header[0], en=header[1]), columns=[BilingualText(ms=c[0], en=c[1]) for c in columns],
                     rows=[TableRow(label=BilingualText(ms=label[0], en=label[1]), cells=cells) for label, cells in rows])


def _family(number: int, objective: str, stem: Text, parameters: list[tuple], derived: list[tuple[str, str]], table: DataTable,
            parts: list[tuple[Text, str, str]], labels: dict[str, tuple[str, str, str | None]], level: str = "application") -> QuestionFamily:
    """``parts`` are (prompt, relation, marks as text); a part's unknown is the name left of its ``=``."""
    parts_ = [Part(prompt=BilingualText(ms=prompt[0], en=prompt[1]), unknown=relation.split("=")[0].strip(), relation=relation, marks=int(marks)) for prompt, relation, marks in parts]
    answers = [part.unknown for part in parts_]
    on_page = {name for part in parts_ for name in PLACEHOLDER.findall(part.prompt.en)} | table.cell_names() | set(PLACEHOLDER.findall(stem[1]))
    declared = [p[0] for p in parameters] + [name for name, _ in derived]
    assert set(labels) == set(declared), (number, set(labels) ^ set(declared))
    quantities = [Quantity(name=name, role="target" if name == answers[-1] else "intermediate" if name in answers else "given" if name in on_page else "constant",
                           unit=labels[name][2], label=Label(ms=labels[name][0], en=labels[name][1])) for name in declared]
    return StructuredFamily(
        family_id=f"demo.{objective.split('.')[1]}.s{number:02d}", objective_id=objective, cognitive_level=level, marks=sum(part.marks for part in parts_),
        stem=BilingualText(ms=stem[0], en=stem[1]), parameters=[Parameter(name=p[0], min=p[1], max=p[2], step=p[3] if len(p) > 3 else 1) for p in parameters],
        derived=[Derived(name=name, expression=expression) for name, expression in derived], quantities=quantities, unknown=answers[-1], relation=parts_[-1].relation,
        table=table, parts=parts_, source_refs=[SourceRef(document_version_id="synthetic-curriculum-v2", chunk_id=CHUNKS[objective])], approval_status="approved")


def structured_families() -> list[QuestionFamily]:
    return [
        _family(1, V, ("Jadual menunjukkan kos membeli buku nota di sebuah kedai. Kos berubah secara langsung dengan bilangan buku nota.",
                       "The table shows the cost of buying notebooks at a shop. The cost varies directly as the number of notebooks."),
                [("k", 2, 9), ("n1", 2, 4), ("n2", 5, 7), ("n3", 8, 10), ("m", 11, 15), ("w", 12, 20)],
                [("c1", "k*n1"), ("c2", "k*n2"), ("c3", "k*n3"), ("t", "k*m"), ("b", "k*w")],
                _table("table", ("Pek", "Pack"), [("Bilangan buku nota", "Number of notebooks"), ("Kos (RM)", "Cost (RM)")],
                       [((f"Pek {i}", f"Pack {i}"), [f"n{i}", f"c{i}"]) for i in (1, 2, 3)]),
                [(("Hitung kos, dalam RM, bagi sebuah buku nota.", "Calculate the cost, in RM, of one notebook."), "k = c1/n1", "2"),
                 (("Hitung kos, dalam RM, bagi {m} buah buku nota.", "Calculate the cost, in RM, of {m} notebooks."), "t = k*m", "2"),
                 (("Dengan RM{b}, berapa buah buku nota yang boleh dibeli?", "How many notebooks can be bought with RM{b}?"), "w = b/k", "2")],
                {"k": ("kos sebuah buku nota", "cost of one notebook", "RM"), "m": ("bilangan buku nota", "number of notebooks", None), "w": ("bilangan buku nota yang dibeli", "notebooks bought", None),
                 **_series("n", 3, "bilangan buku nota, pek", "notebooks in pack"), **_series("c", 3, "kos, pek", "cost of pack", "RM"),
                 "t": ("kos sebilangan buku nota", "cost of the notebooks", "RM"), "b": ("wang yang ada", "money available", "RM")}),
        _family(2, V, ("Jadual menunjukkan bilangan hari yang diambil oleh sekumpulan pekerja untuk mengemas sebuah gudang. Bilangan hari berubah secara songsang dengan bilangan pekerja.",
                       "The table shows the number of days a group of workers takes to clear a warehouse. The number of days varies inversely as the number of workers."),
                [("m", 12, 72, 12), ("w1", 2, 4), ("w2", 6, 12, 6), ("q", 2, 6), ("u", 2, 6)],
                [("d1", "m/w1"), ("d2", "m/w2"), ("t", "m/q"), ("e", "m/u")],
                _table("table", ("Kumpulan", "Group"), [("Bilangan pekerja", "Number of workers"), ("Bilangan hari", "Number of days")],
                       [(("Kumpulan 1", "Group 1"), ["w1", "d1"]), (("Kumpulan 2", "Group 2"), ["w2", "d2"])]),
                [(("Hitung hasil darab bilangan pekerja dengan bilangan hari.", "Calculate the product of the number of workers and the number of days."), "m = w1*d1", "2"),
                 (("Hitung bilangan hari yang diambil oleh {q} orang pekerja.", "Calculate the number of days {q} workers take."), "t = m/q", "2"),
                 (("Gudang itu mesti dikemas dalam {e} hari. Hitung bilangan pekerja yang diperlukan.", "The warehouse must be cleared in {e} days. Calculate the number of workers needed."),
                  "u = m/e", "2")],
                {"m": ("hasil darab pekerja dan hari", "product of workers and days", None), "w1": ("pekerja, kumpulan 1", "workers in group 1", None), "w2": ("pekerja, kumpulan 2", "workers in group 2", None),
                 "q": ("bilangan pekerja", "number of workers", None), "u": ("pekerja yang diperlukan", "workers needed", None), "d1": ("hari, kumpulan 1", "days for group 1", None),
                 "d2": ("hari, kumpulan 2", "days for group 2", None), "t": ("hari yang diambil", "days taken", None), "e": ("hari yang diberi", "days allowed", None)}),
        _family(3, V, ("Jadual menunjukkan nilai x dan y. Diberi bahawa y berubah secara langsung dengan kuasa dua x.",
                       "The table shows values of x and y. It is given that y varies directly as the square of x."),
                [("k", 2, 6), ("x1", 1, 3), ("x2", 4, 5), ("q", 6, 8)],
                [("y1", "k*x1^2"), ("y2", "k*x2^2"), ("t", "k*q^2"), ("d", "t - y2")],
                _table("table", ("Bacaan", "Reading"), [("Nilai x", "Value of x"), ("Nilai y", "Value of y")],
                       [(("Bacaan 1", "Reading 1"), ["x1", "y1"]), (("Bacaan 2", "Reading 2"), ["x2", "y2"])]),
                [(("Hitung pemalar k dengan keadaan y = kx\u00b2.", "Calculate the constant k such that y = kx\u00b2."), "k = y1/x1^2", "2"),
                 (("Hitung nilai y apabila x = {q}.", "Calculate the value of y when x = {q}."), "t = k*q^2", "2"),
                 (("Dengan berapakah nilai y apabila x = {q} melebihi nilai y apabila x = {x2}?", "By how much is the value of y when x = {q} greater than the value of y when x = {x2}?"),
                  "d = t - y2", "2")],
                {"k": ("pemalar ubahan", "constant of variation", None), "x1": ("nilai x, bacaan 1", "x in reading 1", None), "x2": ("nilai x, bacaan 2", "x in reading 2", None),
                 "q": ("nilai x yang ditanya", "the value of x asked", None), "y1": ("nilai y, bacaan 1", "y in reading 1", None), "y2": ("nilai y, bacaan 2", "y in reading 2", None),
                 "t": ("nilai y yang dikira", "the value of y found", None), "d": ("beza nilai y", "difference in y", None)}),
        _family(1, C, ("Jadual menunjukkan harga seunit dan kuantiti tiga barang yang dibeli oleh Puan Sarah.", "The table shows the unit price and quantity of three items bought by Puan Sarah."),
                [("p1", 2, 6), ("p2", 2, 6), ("p3", 2, 6), ("q1", 1, 3), ("q2", 1, 3), ("q3", 1, 3), ("y", 1, 5)],
                [("s", "p1*q1"), ("t", "s + p2*q2 + p3*q3"), ("f", "t + y")],
                _table("table", ("Barang", "Item"), [("Harga seunit (RM)", "Unit price (RM)"), ("Kuantiti", "Quantity")],
                       [(("Roti", "Bread"), ["p1", "q1"]), (("Susu", "Milk"), ["p2", "q2"]), (("Telur", "Eggs"), ["p3", "q3"])]),
                [(("Hitung jumlah harga, dalam RM, bagi roti.", "Calculate the total price, in RM, of the bread."), "s = p1*q1", "2"),
                 (("Hitung jumlah bil, dalam RM, bagi ketiga-tiga barang.", "Calculate the total bill, in RM, for the three items."), "t = s + p2*q2 + p3*q3", "2"),
                 (("Puan Sarah membayar dengan RM{f}. Hitung baki, dalam RM, yang diterimanya.", "Puan Sarah pays with RM{f}. Calculate the change, in RM, she receives."), "y = f - t", "2")],
                {**_series("p", 3, "harga seunit, barang", "unit price of item", "RM"), **_series("q", 3, "kuantiti, barang", "quantity of item"), "y": ("baki", "change", "RM"),
                 "s": ("jumlah harga roti", "total price of the bread", "RM"), "t": ("jumlah bil", "total bill", "RM"), "f": ("wang yang dibayar", "amount paid", "RM")}),
        _family(2, C, ("Jadual menunjukkan simpanan Amir dalam tiga bulan.", "The table shows Amir's savings over three months."),
                [("d1", 50, 150, 50), ("d2", 50, 150, 50), ("d3", 50, 150, 50), ("r", 20, 80, 10), ("w", 10, 40, 10)],
                [("t", "d1 + d2 + d3"), ("g", "t*100/r"), ("b", "t - w")],
                _table("table", ("Bulan", "Month"), [("Simpanan (RM)", "Savings (RM)")],
                       [((f"Bulan {i}", f"Month {i}"), [f"d{i}"]) for i in (1, 2, 3)]),
                [(("Hitung jumlah simpanan, dalam RM, selama tiga bulan itu.", "Calculate the total savings, in RM, over the three months."), "t = d1 + d2 + d3", "2"),
                 (("Jumlah simpanan itu ialah peratus tertentu daripada sasaran RM{g}. Hitung peratus itu.", "The total savings are a percentage of the RM{g} target. Calculate the percentage."),
                  "r = t*100/g", "2"),
                 (("Amir membelanjakan RM{b} daripada simpanannya. Hitung baki simpanannya, dalam RM.", "Amir spends RM{b} of his savings. Calculate his remaining savings, in RM."), "w = t - b", "2")],
                {**_series("d", 3, "simpanan, bulan", "savings in month", "RM"), "r": ("peratus sasaran dicapai", "percentage of the target reached", "percent"), "w": ("baki simpanan", "remaining savings", "RM"),
                 "t": ("jumlah simpanan", "total savings", "RM"), "g": ("sasaran simpanan", "savings target", "RM"), "b": ("wang yang dibelanjakan", "money spent", "RM")}),
        _family(3, C, ("Jadual menunjukkan harga asal dan kadar diskaun bagi tiga barang di sebuah kedai.", "The table shows the original price and discount rate of three items in a shop."),
                [("p1", 100, 500, 100), ("p2", 100, 500, 100), ("p3", 100, 500, 100), ("r1", 10, 40, 10), ("r2", 10, 40, 10), ("r3", 10, 40, 10)],
                [("a", "p1*r1/100"), ("s", "p2 - p2*r2/100"), ("y", "p1 - a + s + p3 - p3*r3/100")],
                _table("table", ("Barang", "Item"), [("Harga asal (RM)", "Original price (RM)"), ("Diskaun (%)", "Discount (%)")],
                       [(("Kasut", "Shoes"), ["p1", "r1"]), (("Beg", "Bag"), ["p2", "r2"]), (("Topi", "Cap"), ["p3", "r3"])]),
                [(("Hitung diskaun, dalam RM, bagi kasut.", "Calculate the discount, in RM, on the shoes."), "a = p1*r1/100", "2"),
                 (("Hitung harga jualan, dalam RM, bagi beg.", "Calculate the selling price, in RM, of the bag."), "s = p2 - p2*r2/100", "2"),
                 (("Hitung jumlah bayaran, dalam RM, bagi ketiga-tiga barang selepas diskaun.", "Calculate the total payment, in RM, for the three items after discounts."),
                  "y = p1 - a + s + p3 - p3*r3/100", "2")],
                {**_series("p", 3, "harga asal, barang", "original price of item", "RM"), **_series("r", 3, "kadar diskaun, barang", "discount rate of item", "percent"),
                 "a": ("diskaun kasut", "discount on the shoes", "RM"), "s": ("harga jualan beg", "selling price of the bag", "RM"), "y": ("jumlah bayaran", "total payment", "RM")}),
        _family(1, M, ("Carta palang menunjukkan jarak yang dilalui oleh seorang penunggang basikal dalam tiga jam.", "The bar chart shows the distance a cyclist rides in three hours."),
                [("v", 20, 30), ("d1", 10, 20), ("d2", 10, 20), ("h", 2, 5)],
                [("d3", "3*v - d1 - d2"), ("t", "d1 + d2 + d3"), ("u", "t/h")],
                _table("bar_chart", ("Jam", "Hour"), [("Jarak (km)", "Distance (km)")], [((f"Jam {i}", f"Hour {i}"), [f"d{i}"]) for i in (1, 2, 3)]),
                [(("Hitung jumlah jarak, dalam km, yang dilalui dalam tiga jam.", "Calculate the total distance, in km, ridden in the three hours."), "t = d1 + d2 + d3", "2"),
                 (("Hitung laju purata, dalam km/j, penunggang basikal itu.", "Calculate the cyclist's average speed, in km/h."), "v = t/3", "2"),
                 (("Sebuah kereta melalui jarak yang sama dalam {h} jam. Hitung laju purata, dalam km/j, kereta itu.", "A car covers the same distance in {h} hours. Calculate the car's average speed, in km/h."),
                  "u = t/h", "2")],
                {"v": ("laju purata penunggang basikal", "cyclist's average speed", "km/h"), **_series("d", 3, "jarak, jam", "distance in hour", "km"), "h": ("masa kereta", "car's time", "h"),
                 "t": ("jumlah jarak", "total distance", "km"), "u": ("laju purata kereta", "car's average speed", "km/h")}),
        _family(2, M, ("Jadual menunjukkan laju sebuah zarah yang memecut secara seragam pada tiga masa.", "The table shows the speed of a particle accelerating uniformly at three times."),
                [("u", 2, 8), ("a", 1, 4), ("t1", 1, 2), ("t2", 3, 4), ("t3", 5, 6), ("e", 2, 5)],
                [("v1", "u + a*t1"), ("v2", "u + a*t2"), ("v3", "u + a*t3"), ("d", "(v1 + v2)*(t2 - t1)/2"), ("y", "v3 + a*e")],
                _table("table", ("Bacaan", "Reading"), [("Masa (s)", "Time (s)"), ("Laju (m/s)", "Speed (m/s)")],
                       [((f"Bacaan {i}", f"Reading {i}"), [f"t{i}", f"v{i}"]) for i in (1, 2, 3)]),
                [(("Hitung pecutan, dalam m/s\u00b2, zarah itu.", "Calculate the particle's acceleration, in m/s\u00b2."), "a = (v2 - v1)/(t2 - t1)", "2"),
                 (("Hitung jarak, dalam m, yang dilalui antara bacaan 1 dengan bacaan 2.", "Calculate the distance, in m, travelled between reading 1 and reading 2."), "d = (v1 + v2)*(t2 - t1)/2", "2"),
                 (("Zarah itu terus memecut pada kadar yang sama. Hitung laju, dalam m/s, zarah itu {e} saat selepas bacaan 3.", "The particle keeps accelerating at the same rate. Calculate its speed, in m/s, {e} seconds after reading 3."),
                  "y = v3 + a*e", "2")],
                {"u": ("laju awal", "initial speed", "m/s"), "a": ("pecutan", "acceleration", "m/s2"), **_series("t", 3, "masa, bacaan", "time of reading", "s"), "e": ("masa tambahan", "extra time", "s"),
                 **_series("v", 3, "laju, bacaan", "speed at reading", "m/s"), "d": ("jarak yang dilalui", "distance travelled", "m"), "y": ("laju akhir", "final speed", "m/s")}),
        _family(3, M, ("Carta palang menunjukkan masa, dalam minit, yang diambil oleh sebuah lori bagi tiga bahagian perjalanan.", "The bar chart shows the time, in minutes, a lorry takes for three legs of a journey."),
                [("m1", 10, 40, 10), ("m2", 10, 40, 10), ("m3", 10, 40, 10), ("v", 6, 30, 6), ("x", 20, 50, 10)],
                [("t", "m1 + m2 + m3"), ("j", "v*t/60"), ("z", "v*x/60")],
                _table("bar_chart", ("Bahagian", "Leg"), [("Masa (min)", "Time (min)")], [((f"Bahagian {i}", f"Leg {i}"), [f"m{i}"]) for i in (1, 2, 3)]),
                [(("Hitung jumlah masa, dalam minit, bagi perjalanan itu.", "Calculate the total time, in minutes, of the journey."), "t = m1 + m2 + m3", "2"),
                 (("Jumlah jarak perjalanan itu ialah {j} km. Hitung laju purata, dalam km/j, lori itu.", "The total distance of the journey is {j} km. Calculate the lorry's average speed, in km/h."),
                  "v = j*60/t", "2"),
                 (("Dengan laju purata yang sama, hitung jarak, dalam km, yang dilalui dalam {x} minit.", "At the same average speed, calculate the distance, in km, travelled in {x} minutes."),
                  "z = v*x/60", "2")],
                {**_series("m", 3, "masa, bahagian", "time of leg", "min"), "v": ("laju purata", "average speed", "km/h"), "x": ("masa yang diberi", "time given", "min"), "t": ("jumlah masa", "total time", "min"),
                 "j": ("jumlah jarak", "total distance", "km"), "z": ("jarak yang dilalui", "distance travelled", "km")}),
    ]


def structured_blueprint() -> BlueprintContent:
    """The demonstration paper plus one structured question of 6 marks on each objective that has them."""
    base = demo_blueprint()
    section = BlueprintSection(id="B", title=BilingualText(ms="Bahagian B: Berstruktur", en="Section B: Structured"),
                               slots=[BlueprintSlot(objective_id=o, marks=STRUCTURED_MARKS, count=1, kind="structured") for o in (V, C, M)])
    return BlueprintContent.model_validate({**base.model_dump(exclude={"version"}), "id": "synthetic-structured", "reserve_count": 1,
                                            "sitting": base.sitting.model_copy(update={"paper_code": "MATH-STRUCT-1"}).model_dump(), "sections": [*base.sections, section],
                                            "total_marks": sum(MARKS.values()) + 3 * STRUCTURED_MARKS})
