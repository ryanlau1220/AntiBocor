// Shared layout for candidate papers and marking schemes.
// Every value in `data` is a string or number rendered verbatim; only q.math,
// produced by the trusted expression renderer and whitelisted in pdf.py, is
// evaluated, and only as math.

#let notice = "Soalan belum ditentukur; kesetaraan psikometrik antara varian belum ditentukan. / Items are uncalibrated; psychometric equivalence between variants is not established."

#let exam(data, body) = {
  set page(
    paper: "a4",
    margin: (x: 20mm, top: 18mm, bottom: 22mm),
    header: align(center, text(size: 8pt, tracking: 2pt, fill: rgb("#8a6d1f"))[SINTETIK · SYNTHETIC · DEMONSTRATION ONLY]),
    footer: {
      set text(size: 7pt, fill: rgb("#666666"))
      set par(leading: 0.5em)
      grid(columns: (1fr, auto), [Varian / Variant: #data.form_id], context counter(page).display("1 / 1", both: true))
      v(1.5mm, weak: true)
      notice
    },
  )
  set text(font: "DejaVu Sans", size: 10pt)
  set par(leading: 0.65em)
  body
}

#let qr(rows, size: 24mm) = box(width: size, height: size, {
  let cell = size / rows.len()
  for (y, row) in rows.enumerate() {
    for (x, bit) in row.clusters().enumerate() {
      if bit == "1" {
        place(top + left, dx: x * cell, dy: y * cell, rect(width: cell, height: cell, fill: black, stroke: none))
      }
    }
  }
})

#let title-block(data) = [
  #grid(columns: (1fr, auto), gutter: 8mm, [
    #text(size: 15pt, weight: "bold")[#data.title.ms] \
    #text(size: 11pt, style: "italic")[#data.title.en]
    #v(3mm)
    #text(size: 9pt, weight: "bold", tracking: 1pt)[#data.kind]
    #v(2mm)
    #text(size: 8.5pt)[Kod kertas / Paper code: #data.paper_code \ Varian / Variant: #data.form_id \ Untuk / For: #data.held_for \ Disimpan di / Held at: #data.held_at \ Tarikh / Date: #data.date \ Jumlah markah / Total marks: #data.total_marks]
  ], qr(data.qr))
  #v(3mm)
  #line(length: 100%, stroke: 0.6pt)
]

// One row of four options in the prompt column. Only marking schemes pass a
// key, which is set in bold.
#let options(q, key: none) = pad(left: 10mm, grid(
  columns: (1fr,) * 4,
  column-gutter: 4mm,
  ..q.options.map(o => if o.label == key { strong(o.label + ". " + o.text) } else [#strong(o.label + ".") #o.text]),
))

#let question(q, body) = block(breakable: false, width: 100%, {
  grid(
    columns: (8mm, 1fr, auto),
    gutter: 2mm,
    strong(str(q.number) + "."),
    [#q.prompt.ms \ #emph(q.prompt.en)],
    text(size: 8.5pt, "[" + str(q.marks) + " markah / marks]"),
  )
  if q.math != none {
    align(center, math.equation(block: true, eval(q.math, mode: "math")))
  }
  body
})

// A table or bar chart of the values the candidate is given. Every cell and
// label is a string rendered verbatim; the bars are plain rectangles scaled to
// the largest value, with each value printed above its bar.
#let data-table(t) = {
  let header = (t.label_header, ..t.columns).map(c => strong[#c.ms \ #emph(c.en)])
  figure(
    alt: t.description.en,
    kind: "table",
    supplement: none,
    table(
      columns: (auto,) + (1fr,) * t.columns.len(),
      align: (left, ..(center,) * t.columns.len()),
      inset: 4pt,
      stroke: 0.5pt + luma(110),
      ..header,
      ..t.rows.map(r => ([#r.label.ms / #emph(r.label.en)], ..r.cells.map(c => c.value))).flatten(),
    ),
  )
}

#let bar-chart(t) = {
  let values = t.rows.map(r => int(r.cells.at(0).value))
  let top = calc.max(..values)
  let plot = 34mm
  figure(
    alt: t.description.en,
    kind: "chart",
    supplement: none,
    {
      text(size: 8.5pt)[#t.columns.at(0).ms / #emph(t.columns.at(0).en)]
      v(1mm)
      block(stroke: (left: 0.6pt, bottom: 0.6pt), inset: (x: 4mm, top: 2mm), width: 70%, grid(
        columns: (1fr,) * values.len(),
        column-gutter: 6mm,
        ..t.rows.zip(values).map(((row, value)) => align(center + bottom, stack(
          dir: ttb,
          spacing: 1mm,
          text(size: 8pt)[#value],
          rect(width: 100%, height: plot * value / top, fill: rgb("#8a6d1f").lighten(55%), stroke: 0.5pt + rgb("#8a6d1f")),
          text(size: 8pt)[#row.label.ms / #emph(row.label.en)],
        ))),
      ))
    },
  )
}

#let structured-table(q) = if q.table != none {
  pad(left: 10mm, y: 1mm, if q.table.display == "bar_chart" { bar-chart(q.table) } else { data-table(q.table) })
}

// The lettered parts. A marking scheme passes with-answers to add each part's answer and working.
#let parts(q, with-answers: false) = pad(left: 10mm, for p in q.parts {
  block(breakable: false, width: 100%, spacing: 3mm, {
    grid(
      columns: (8mm, 1fr, auto),
      gutter: 2mm,
      strong("(" + p.letter + ")"),
      [#p.prompt.ms \ #emph(p.prompt.en)],
      text(size: 8.5pt, "[" + str(p.marks) + "]"),
    )
    if with-answers {
      pad(left: 10mm, text(size: 8.5pt)[*Jawapan / Answer: #p.answer* · #p.working.text = #p.working.value (#p.marks)])
    } else {
      v(14mm)
    }
  })
})
