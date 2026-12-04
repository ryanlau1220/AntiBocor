"""Clearly synthetic, pre-approved inventory and distribution for the resettable demo.

Every family is an original question written for this demonstration. Centre
names use towns only; candidate counts are invented.
"""
from datetime import datetime

from antibocor.domain.models import (
    MYT, Batch, BilingualText, Blueprint, BlueprintSection, BlueprintSlot, Centre, CompileRequest, Derived, Distractor, Label, MultipleChoiceFamily, NumericFamily,
    Objective, Parameter, Quantity, QuestionFamily, Sitting, SourceRef, StandardRef, StorageSite,
)

SOURCE_ID = "synthetic-curriculum-v2"

# Standard codes and titles are as printed in the BPK DSKP KSSM Mathematics Form 4 and 5, English edition
# (2019; PDF sha256 1de8ad1c…, 138 pages), imported locally and never redistributed. Its Form 5 direct-variation
# learning standards are printed 1.0.1 to 1.0.4 under content standard 1.1.
DSKP_F4 = "DSKP KSSM Mathematics Form 4 (2019, English edition)"
DSKP_F5 = "DSKP KSSM Mathematics Form 5 (2019, English edition)"
OBJECTIVES = [
    # Forms 4 and 5 have no linear-equations-in-one-variable topic; it is taught in lower secondary.
    Objective(id="algebra.linear", title=BilingualText(ms="Persamaan linear dalam satu pemboleh ubah", en="Linear equations in one variable"),
              description=BilingualText(
                  ms="Membentuk dan menyelesaikan persamaan linear dalam satu pemboleh ubah, termasuk persamaan dengan tanda kurung, pecahan dan pemboleh ubah "
                     "pada kedua-dua belah. Menulis ungkapan algebra daripada situasi harian dan menyemak penyelesaian secara penggantian.",
                  en="Form and solve linear equations in one variable, including equations with brackets, fractions and the variable on both sides. "
                     "Write algebraic expressions from everyday situations and check the solution by substitution."),
              keywords_ms=["persamaan linear", "pemboleh ubah", "ungkapan algebra", "penyelesaian", "penggantian"], standards=[],
              curriculum_ref=f"{SOURCE_ID} §1"),
    Objective(id="relations.variation", title=BilingualText(ms="Ubahan", en="Variation"),
              description=BilingualText(
                  ms="Menerangkan maksud ubahan langsung, ubahan songsang dan ubahan bergabung, serta menentukan hubungan antara dua atau lebih pemboleh ubah. "
                     "Menentukan pemalar ubahan daripada satu pasangan nilai dan menyelesaikan masalah yang melibatkan ubahan.",
                  en="Explain the meaning of direct, inverse and combined (joint) variation and determine the relation between two or more variables. "
                     "Determine the constant of variation from one pair of values and solve problems involving variation."),
              keywords_ms=["ubahan langsung", "ubahan songsang", "ubahan bergabung", "pemalar ubahan"],
              standards=[StandardRef(curriculum=DSKP_F5, code="1.1", title="Direct Variation"), StandardRef(curriculum=DSKP_F5, code="1.2", title="Inverse Variation"),
                         StandardRef(curriculum=DSKP_F5, code="1.3", title="Combined variation")],
              curriculum_ref=f"{SOURCE_ID} §2"),
    Objective(id="consumer.money", title=BilingualText(ms="Matematik pengguna", en="Consumer mathematics"),
              description=BilingualText(
                  ms="Pengurusan kewangan peribadi: simpanan, pelaburan, faedah, kredit dan hutang. Insurans, termasuk premium, deduktibel dan ko-insurans, "
                     "serta percukaian: mengira cukai jualan, cukai pendapatan dan cukai lain dalam ringgit (RM).",
                  en="Personal financial management: savings, investment, interest, credit and debt. Insurance, including premiums, deductibles and co-insurance, "
                     "and taxation: calculating sales tax, income tax and other taxes in ringgit (RM)."),
              keywords_ms=["pengurusan kewangan", "simpanan", "pelaburan", "faedah", "kredit dan hutang", "insurans", "percukaian", "cukai"],
              standards=[StandardRef(curriculum=DSKP_F4, code="10.1", title="Financial Planning and Management"),
                         StandardRef(curriculum=DSKP_F5, code="3.1", title="Risk and insurance coverage"), StandardRef(curriculum=DSKP_F5, code="4.1", title="Taxation")],
              curriculum_ref=f"{SOURCE_ID} §3"),
    Objective(id="measurement.motion", title=BilingualText(ms="Laju, jarak dan masa", en="Speed, distance and time"),
              description=BilingualText(
                  ms="Graf gerakan: melukis dan mentafsir graf jarak-masa dan graf laju-masa. Mengira laju, laju purata, jarak dan masa, serta pecutan "
                     "dan jarak yang dilalui daripada luas di bawah graf laju-masa.",
                  en="Graphs of motion: draw and interpret distance-time and speed-time graphs. Calculate speed, average speed, distance and time, "
                     "and acceleration and the distance travelled from the area under a speed-time graph."),
              keywords_ms=["graf gerakan", "laju", "pecutan", "graf jarak-masa", "graf laju-masa"],
              standards=[StandardRef(curriculum=DSKP_F4, code="7.1", title="Distance-Time Graphs"), StandardRef(curriculum=DSKP_F4, code="7.2", title="Speed-Time Graphs")],
              curriculum_ref=f"{SOURCE_ID} §4"),
]
CHUNKS = {"algebra.linear": "sec-1-linear", "relations.variation": "sec-2-variation", "consumer.money": "sec-3-consumer", "measurement.motion": "sec-4-motion"}
MARKS = {"algebra.linear": 3, "relations.variation": 3, "consumer.money": 3, "measurement.motion": 2}


def _family(number: int, objective: str, ms: str, en: str, parameters: list[tuple], relation: str, unknown: str,
            quantities: tuple[tuple, ...], derived: list[tuple[str, str]] = (), show: bool = False,
            distractors: tuple[tuple[str, str, str], ...] = ()) -> QuestionFamily:
    prefix = objective.split(".")[1]
    fields = dict(
        family_id=f"demo.{prefix}.{number:03d}", objective_id=objective, marks=MARKS[objective], stem=BilingualText(ms=ms, en=en),
        parameters=[Parameter(name=p[0], min=p[1], max=p[2], step=p[3] if len(p) > 3 else 1) for p in parameters],
        derived=[Derived(name=name, expression=expression) for name, expression in derived],
        quantities=[Quantity(name=q[0], role=q[1], unit=q[2], label=Label(ms=q[3], en=q[4])) for q in quantities],
        unknown=unknown, relation=relation, show_relation=show,
        source_refs=[SourceRef(document_version_id=SOURCE_ID, chunk_id=CHUNKS[objective])], approval_status="approved",
    )
    if distractors:
        return MultipleChoiceFamily(**fields, distractors=[Distractor(expression=e, rationale=BilingualText(ms=rms, en=ren)) for e, rms, ren in distractors])
    return NumericFamily(**fields)


def demo_families() -> list[QuestionFamily]:
    L, V, C, M = "algebra.linear", "relations.variation", "consumer.money", "measurement.motion"
    return [
        _family(1, L, "Selesaikan persamaan linear berikut.", "Solve the linear equation.", [("a", 2, 9), ("x", 1, 12), ("b", 1, 20)], "a*x + b = c", "x",
                (("a", "given", None, "pekali a", "coefficient a"), ("x", "target", None, "nilai x", "value of x"), ("b", "given", None, "pemalar b", "constant b"),
                 ("c", "intermediate", None, "sebutan malar c", "constant term c")), [("c", "a*x + b")], show=True),
        _family(2, L, "Selesaikan persamaan yang melibatkan tanda kurung berikut.", "Solve the equation involving brackets.", [("a", 3, 6), ("x", 1, 10), ("b", 1, 9)], "a*(x + b) = c", "x",
                (("a", "given", None, "pekali a", "coefficient a"), ("x", "target", None, "nilai x", "value of x"), ("b", "given", None, "pemalar b", "constant b"),
                 ("c", "intermediate", None, "hasil c", "result c")), [("c", "a*(x + b)")], show=True,
                distractors=(("c/a", "lupa menolak b", "forgot to subtract b"), ("c/a + b", "menambah b bukannya menolak", "added b instead of subtracting"),
                             ("c - b", "lupa membahagi dengan a", "forgot to divide by a"))),
        _family(3, L, "Cari nilai x yang memuaskan persamaan berikut.", "Find the value of x that satisfies the equation.", [("a", 2, 5), ("k", 1, 10), ("b", 1, 10)], "x/a + b = c", "x",
                (("a", "given", None, "pekali a", "coefficient a"), ("k", "constant", None, "pemalar k", "constant k"), ("b", "given", None, "pemalar b", "constant b"),
                 ("x", "target", None, "nilai x", "value of x"), ("c", "intermediate", None, "hasil c", "result c")), [("x", "a*k"), ("c", "k + b")], show=True,
                distractors=(("c - b", "lupa mendarab dengan a", "forgot to multiply by a"), ("a*c", "lupa menolak b dahulu", "did not subtract b first"),
                             ("a*(c + b)", "menambah b bukannya menolak", "added b instead of subtracting"))),
        _family(4, L, "Selesaikan persamaan yang mempunyai x pada kedua-dua belah.", "Solve the equation with x on both sides.", [("a", 5, 9), ("c", 1, 4), ("x", 1, 10), ("b", 1, 10)], "a*x + b = c*x + d", "x",
                (("a", "given", None, "pekali kiri a", "left coefficient a"), ("c", "given", None, "pekali kanan c", "right coefficient c"), ("x", "target", None, "nilai x", "value of x"),
                 ("b", "given", None, "pemalar kiri b", "left constant b"), ("d", "intermediate", None, "pemalar kanan d", "right constant d")), [("d", "(a - c)*x + b")], show=True),
        _family(5, L, "Ali mempunyai RM{t}. Selepas membeli {n} batang pen yang sama harga, dia mempunyai baki RM{r}. Hitung harga, dalam RM, sebatang pen.",
                "Ali has RM{t}. After buying {n} identical pens, he has RM{r} left. Calculate the price, in RM, of one pen.", [("x", 1, 8), ("n", 2, 6), ("r", 1, 20)], "t - n*x = r", "x",
                (("x", "target", "RM", "harga sebatang pen", "price of one pen"), ("n", "given", None, "bilangan pen", "number of pens"), ("r", "given", "RM", "baki wang", "amount left"),
                 ("t", "intermediate", "RM", "jumlah wang Ali", "amount Ali has")), [("t", "r + n*x")]),
        _family(6, L, "Umur Encik Rahman ialah {k} kali umur anaknya. Jumlah umur mereka ialah {s} tahun. Hitung umur, dalam tahun, anaknya.",
                "Mr Rahman is {k} times as old as his son. The sum of their ages is {s} years. Calculate the son's age, in years.", [("k", 3, 6), ("x", 5, 12)], "k*x + x = s", "x",
                (("k", "constant", None, "gandaan umur", "age multiple"), ("x", "target", "year", "umur anaknya", "son's age"),
                 ("s", "intermediate", "year", "jumlah umur mereka", "sum of their ages")), [("s", "k*x + x")]),
        _family(1, V, "Diberi y berubah secara langsung dengan x dan y = {r} apabila x = {p}. Hitung nilai y apabila x = {q}.",
                "Given that y varies directly as x and y = {r} when x = {p}, find the value of y when x = {q}.", [("k", 2, 9), ("p", 2, 6), ("q", 7, 12)], "y = r*q/p", "y",
                (("k", "constant", None, "pemalar ubahan", "constant of variation"), ("p", "given", None, "nilai x awal", "first value of x"), ("q", "given", None, "nilai x akhir", "second value of x"),
                 ("r", "intermediate", None, "nilai y awal", "first value of y"), ("y", "target", None, "nilai y", "value of y")), [("r", "k*p"), ("y", "k*q")]),
        _family(2, V, "Diberi y berubah secara langsung dengan kuasa dua x dan y = {r} apabila x = {p}. Hitung nilai y apabila x = {q}.",
                "Given that y varies directly as the square of x and y = {r} when x = {p}, find the value of y when x = {q}.", [("k", 1, 5), ("p", 2, 3), ("q", 4, 6)], "y = r*q^2/p^2", "y",
                (("k", "constant", None, "pemalar ubahan", "constant of variation"), ("p", "given", None, "nilai x awal", "first value of x"), ("q", "given", None, "nilai x akhir", "second value of x"),
                 ("r", "intermediate", None, "nilai y awal", "first value of y"), ("y", "target", None, "nilai y", "value of y")), [("r", "k*p^2"), ("y", "k*q^2")],
                distractors=(("r*q/p", "mengabaikan kuasa dua", "ignored the square"), ("r*q^2", "lupa membahagi dengan p kuasa dua", "forgot to divide by p squared"),
                             ("r*q^2/p", "membahagi dengan p bukan p kuasa dua", "divided by p not p squared"))),
        _family(3, V, "Masa yang diambil untuk mengecat sebuah dewan berubah secara songsang dengan bilangan pengecat. {p} orang pengecat mengambil masa {r} jam. Berapa jamkah masa yang diambil oleh {q} orang pengecat?",
                "The time taken to paint a hall varies inversely as the number of painters. {p} painters take {r} hours. How many hours do {q} painters take?", [("m", 1, 4), ("p", 2, 4), ("q", 5, 8)], "h = r*p/q", "h",
                (("m", "constant", None, "jumlah jam kerja", "total painter-hours"), ("p", "given", None, "bilangan pengecat awal", "first number of painters"),
                 ("q", "given", None, "bilangan pengecat", "number of painters"), ("r", "intermediate", "h", "masa awal", "first time taken"), ("h", "target", "h", "masa", "hours")), [("r", "q*m"), ("h", "p*m")]),
        _family(4, V, "Diberi z berubah secara langsung dengan x dan y. Apabila x = {a} dan y = {b}, z = {r}. Hitung nilai z apabila x = {c} dan y = {d}.",
                "Given that z varies jointly as x and y. When x = {a} and y = {b}, z = {r}. Find the value of z when x = {c} and y = {d}.", [("k", 1, 4), ("a", 1, 3), ("b", 1, 3), ("c", 4, 6), ("d", 4, 6)], "z = r*c*d/(a*b)", "z",
                (("k", "constant", None, "pemalar ubahan", "constant of variation"), ("a", "given", None, "nilai x awal", "first value of x"), ("b", "given", None, "nilai y awal", "first value of y"),
                 ("c", "given", None, "nilai x akhir", "second value of x"), ("d", "given", None, "nilai y akhir", "second value of y"),
                 ("r", "intermediate", None, "nilai z awal", "first value of z"), ("z", "target", None, "nilai z", "value of z")), [("r", "k*a*b"), ("z", "k*c*d")]),
        _family(5, V, "Diberi p berubah secara langsung dengan q dan p = {r} apabila q = {s}. Cari nilai pemalar k dengan keadaan p = kq.",
                "Given that p varies directly as q and p = {r} when q = {s}, find the constant k such that p = kq.", [("k", 2, 12), ("s", 3, 10)], "r = k*s", "k",
                (("k", "target", None, "pemalar k", "constant k"), ("s", "given", None, "nilai q", "value of q"), ("r", "intermediate", None, "nilai p", "value of p")), [("r", "k*s")],
                distractors=(("r*s", "mendarab bukannya membahagi", "multiplied instead of dividing"), ("r - s", "menolak bukannya membahagi", "subtracted instead of dividing"),
                             ("r + s", "menambah bukannya membahagi", "added instead of dividing"))),
        _family(6, V, "Daya tarikan antara dua magnet berubah secara songsang dengan kuasa dua jarak di antara magnet itu. Daya ialah {r} N apabila jarak ialah {p} cm. Hitung daya, dalam N, apabila jarak ialah {q} cm.",
                "The force between two magnets varies inversely as the square of the distance between them. The force is {r} N when the distance is {p} cm. Calculate the force, in N, when the distance is {q} cm.", [("m", 1, 3), ("p", 1, 3), ("q", 4, 6)], "f = r*p^2/q^2", "f",
                (("m", "constant", None, "pemalar ubahan", "constant of variation"), ("p", "given", None, "jarak awal", "first distance"), ("q", "given", None, "jarak akhir", "second distance"),
                 ("r", "intermediate", "N", "daya awal", "first force"), ("f", "target", "N", "daya", "force")), [("r", "m*q^2"), ("f", "m*p^2")]),
        _family(1, C, "Harga asal sehelai baju ialah RM{p}. Sebuah kedai memberi diskaun {r}%. Hitung harga jualan, dalam RM, baju itu.",
                "The original price of a shirt is RM{p}. A shop gives a {r}% discount. Calculate the selling price, in RM, of the shirt.", [("p", 120, 300, 20), ("r", 10, 45, 5)], "y = p*(100 - r)/100", "y",
                (("p", "given", "RM", "harga asal", "original price"), ("r", "given", "percent", "kadar diskaun", "discount rate"), ("y", "target", "RM", "harga jualan", "selling price")), [("y", "p*(100 - r)/100")],
                distractors=(("p*r/100", "mengira jumlah diskaun", "found the discount amount"), ("p - r", "menolak peratus sebagai wang", "subtracted the percent as money"),
                             ("p + p*r/100", "menambah bukannya menolak diskaun", "added the discount instead of subtracting"))),
        _family(2, C, "Harga sebuah kipas ialah RM{p} sebelum cukai jualan {r}% dikenakan. Hitung jumlah bayaran, dalam RM, bagi kipas itu.",
                "A fan costs RM{p} before a {r}% sales tax is added. Calculate the total amount paid, in RM, for the fan.", [("p", 20, 300, 20), ("r", 5, 10, 5)], "y = p + p*r/100", "y",
                (("p", "given", "RM", "harga asal", "original price"), ("r", "given", "percent", "kadar cukai", "tax rate"), ("y", "target", "RM", "jumlah bayaran", "total amount paid")), [("y", "p + p*r/100")]),
        _family(3, C, "Encik Lim menyimpan RM{p} dalam akaun simpanan yang memberi faedah mudah {r}% setahun. Hitung faedah, dalam RM, yang diperoleh selepas {t} tahun.",
                "Mr Lim saves RM{p} in an account that pays {r}% simple interest per year. Calculate the interest, in RM, earned after {t} years.", [("p", 1000, 5000, 500), ("r", 2, 6), ("t", 2, 5)], "i = p*r*t/100", "i",
                (("p", "given", "RM", "wang simpanan", "amount saved"), ("r", "given", "percent", "kadar faedah", "interest rate"), ("t", "given", None, "tempoh simpanan", "number of years"),
                 ("i", "target", "RM", "faedah", "interest")), [("i", "p*r*t/100")],
                distractors=(("p*r/100", "mengira faedah satu tahun sahaja", "found one year of interest only"), ("p + p*r*t/100", "menambah modal kepada faedah", "added the principal to the interest"),
                             ("p*r*t", "lupa membahagi dengan 100", "forgot to divide by 100"))),
        _family(4, C, "Seorang jurujual menerima komisen {r}% daripada jumlah jualannya. Pada bulan Mac, dia menerima komisen sebanyak RM{c}. Hitung jumlah jualannya, dalam RM, pada bulan itu.",
                "A salesperson earns a {r}% commission on total sales. In March, she received RM{c} in commission. Calculate her total sales, in RM, for that month.", [("s", 1000, 9000, 500), ("r", 2, 10)], "s*r/100 = c", "s",
                (("s", "target", "RM", "jumlah jualannya", "total sales"), ("r", "given", "percent", "kadar komisen", "commission rate"), ("c", "intermediate", "RM", "komisen diterima", "commission received")), [("c", "s*r/100")]),
        _family(5, C, "Harga sebuah telefon pintar turun daripada RM{p} kepada RM{q}. Hitung peratus penurunan harga telefon itu.",
                "The price of a smartphone falls from RM{p} to RM{q}. Calculate the percentage decrease in its price.", [("p", 100, 1000, 100), ("r", 5, 50, 5)], "r = (p - q)*100/p", "r",
                (("p", "given", "RM", "harga asal", "original price"), ("r", "target", "percent", "peratus penurunan", "percentage decrease"), ("q", "intermediate", "RM", "harga baharu", "new price")), [("q", "p - p*r/100")]),
        _family(6, C, "Polisi insurans kereta Encik Daud mempunyai deduktibel sebanyak RM{d}. Kos pembaikan keretanya ialah RM{k}. Hitung bayaran pampasan, dalam RM, oleh syarikat insurans.",
                "Mr Daud's car insurance policy has a deductible of RM{d}. The repair cost is RM{k}. Calculate the compensation, in RM, paid by the insurance company.", [("y", 500, 5000, 100), ("d", 200, 1000, 100)], "y = k - d", "y",
                (("y", "target", "RM", "bayaran pampasan", "compensation"), ("d", "given", "RM", "deduktibel", "deductible"), ("k", "intermediate", "RM", "kos pembaikan", "repair cost")), [("k", "y + d")]),
        _family(1, M, "Sebuah kereta bergerak sejauh {d} km dalam masa {t} jam. Hitung laju purata, dalam km/j, kereta itu.",
                "A car travels {d} km in {t} hours. Calculate its average speed, in km/h.", [("v", 40, 110, 5), ("t", 2, 5)], "v = d/t", "v",
                (("v", "target", "km/h", "laju purata", "average speed"), ("t", "given", "h", "masa perjalanan", "time taken"), ("d", "intermediate", "km", "jarak", "distance")), [("d", "v*t")]),
        _family(2, M, "Sebuah bas bergerak dengan laju seragam {v} km/j selama {t} jam. Hitung jarak, dalam km, yang dilalui oleh bas itu.",
                "A bus travels at a uniform speed of {v} km/h for {t} hours. Calculate the distance, in km, travelled by the bus.", [("v", 40, 100, 5), ("t", 2, 6)], "d = v*t", "d",
                (("v", "given", "km/h", "laju seragam", "uniform speed"), ("t", "given", "h", "tempoh masa", "time taken"), ("d", "target", "km", "jarak", "distance")), [("d", "v*t")]),
        _family(3, M, "Seorang penunggang basikal mengayuh sejauh {d} km dengan laju purata {v} km/j. Hitung masa, dalam minit, yang diambil.",
                "A cyclist rides {d} km at an average speed of {v} km/h. Calculate the time taken, in minutes.", [("v", 12, 24, 6), ("k", 1, 9)], "m = d*60/v", "m",
                (("v", "given", "km/h", "laju purata", "average speed"), ("k", "constant", None, "pemalar masa", "time helper"), ("m", "target", "min", "masa", "time taken"),
                 ("d", "intermediate", "km", "jarak", "distance")), [("m", "10*k"), ("d", "v*k/6")]),
        _family(4, M, "Encik Ali memandu sejauh {e} km dalam masa {a} jam, kemudian sejauh {f} km lagi dalam masa {b} jam. Hitung laju purata, dalam km/j, bagi keseluruhan perjalanan itu.",
                "Mr Ali drives {e} km in {a} hours, then a further {f} km in {b} hours. Calculate his average speed, in km/h, for the whole journey.", [("v", 50, 90, 10), ("a", 2, 3), ("b", 2, 3), ("w", 5, 15, 5)], "v = (e + f)/(a + b)", "v",
                (("v", "target", "km/h", "laju purata", "average speed"), ("a", "given", "h", "masa bahagian pertama", "first duration"), ("b", "given", "h", "masa bahagian kedua", "second duration"),
                 ("w", "constant", None, "pemalar laju", "speed helper"), ("e", "intermediate", "km", "jarak bahagian pertama", "first distance"),
                 ("f", "intermediate", "km", "jarak bahagian kedua", "second distance")), [("e", "(v + w)*a"), ("f", "v*b - w*a")]),
        _family(5, M, "Laju sebuah zarah bertambah secara seragam daripada {u} m/s kepada {w} m/s dalam masa {t} saat. Hitung pecutan, dalam m/s\u00b2, zarah itu.",
                "The speed of a particle increases uniformly from {u} m/s to {w} m/s in {t} seconds. Calculate its acceleration, in m/s\u00b2.", [("a", 1, 6), ("t", 2, 8), ("m", 1, 2)], "a = (w - u)/t", "a",
                (("a", "target", "m/s2", "pecutan", "acceleration"), ("t", "given", "s", "tempoh masa", "time taken"), ("m", "constant", None, "pemalar laju", "speed helper"),
                 ("u", "intermediate", "m/s", "laju awal", "initial speed"), ("w", "intermediate", "m/s", "laju akhir", "final speed")), [("u", "m*t"), ("w", "u + a*t")],
                distractors=(("w/t", "mengabaikan laju awal", "ignored the initial speed"), ("(w + u)/t", "menambah bukannya menolak laju", "added the speeds instead of subtracting"),
                             ("(w - u)*t", "mendarab bukannya membahagi masa", "multiplied by time instead of dividing"))),
        _family(6, M, "Seorang pelari memecut secara seragam daripada {u} m/s kepada {w} m/s dalam masa {t} saat. Hitung jarak, dalam m, yang dilalui dalam tempoh itu.",
                "A runner accelerates uniformly from {u} m/s to {w} m/s in {t} seconds. Calculate the distance, in m, travelled in that time.", [("u", 1, 6), ("w", 7, 12), ("t", 2, 10, 2)], "s = (u + w)*t/2", "s",
                (("u", "given", "m/s", "laju awal", "initial speed"), ("w", "given", "m/s", "laju akhir", "final speed"), ("t", "given", "s", "tempoh masa", "time taken"),
                 ("s", "target", "m", "jarak", "distance")), [("s", "(u + w)*t/2")],
                distractors=(("(u + w)*t", "lupa membahagi dengan dua", "forgot to divide by two"), ("w*t", "menggunakan laju akhir sahaja", "used the final speed only"),
                             ("(w - u)*t/2", "menolak bukannya menambah laju", "subtracted the speeds instead of adding"))),
    ]


def demo_sites() -> list[StorageSite]:
    return [
        StorageSite(id="vault-prk-01", name="Perak vault 01", kind="vault", region="Perak"),
        StorageSite(id="vault-sgr-02", name="Selangor vault 02", kind="vault", region="Selangor"),
        StorageSite(id="vault-sbh-03", name="Sabah vault 03", kind="vault", region="Sabah"),
        StorageSite(id="store-reserve", name="National reserve store", kind="reserve_store", region="Putrajaya"),
    ]


def demo_batches() -> list[Batch]:
    return [
        Batch(id="batch-prk", name="Perak", storage_site_id="vault-prk-01", centres=[Centre(id="prk-ipoh", name="Ipoh centre", candidate_count=640), Centre(id="prk-taiping", name="Taiping centre", candidate_count=520)]),
        Batch(id="batch-sgr", name="Selangor", storage_site_id="vault-sgr-02", centres=[Centre(id="sgr-shah-alam", name="Shah Alam centre", candidate_count=880), Centre(id="sgr-klang", name="Klang centre", candidate_count=760)]),
        Batch(id="batch-sbh", name="Sabah", storage_site_id="vault-sbh-03", centres=[Centre(id="sbh-kota-kinabalu", name="Kota Kinabalu centre", candidate_count=410), Centre(id="sbh-sandakan", name="Sandakan centre", candidate_count=350)]),
    ]


def demo_blueprint() -> Blueprint:
    return Blueprint(
        id="demo-mathematics", version=1, reserve_count=2, subject="Mathematics", total_marks=sum(MARKS.values()),
        title=BilingualText(ms="Matematik: Kertas Demonstrasi", en="Mathematics: Demonstration Paper"),
        sections=[BlueprintSection(id="A", title=BilingualText(ms="Bahagian A", en="Section A"),
                                   slots=[BlueprintSlot(objective_id=o.id, marks=MARKS[o.id]) for o in OBJECTIVES])],
        sitting=Sitting(paper_code="MATH-DEMO-2", starts_at=datetime(2026, 12, 14, 8, 0, tzinfo=MYT), ends_at=datetime(2026, 12, 14, 10, 30, tzinfo=MYT)),
    )


def demo_request() -> CompileRequest:
    return CompileRequest(blueprint=demo_blueprint(), families=demo_families(), batches=demo_batches(), storage_sites=demo_sites(),
                          reserve_storage_site_id="store-reserve", reserve_count=2)
