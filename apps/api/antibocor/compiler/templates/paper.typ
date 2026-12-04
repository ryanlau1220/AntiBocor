#import "common.typ": *

#let data = json(bytes(sys.inputs.data))
#show: exam.with(data)

#title-block(data)
#text(size: 8.5pt)[Jawab semua soalan. Tunjukkan langkah kerja anda. \ #emph[Answer all questions. Show your working.]]

#for q in data.questions {
  if "section" in q {
    v(5mm)
    text(size: 11pt, weight: "bold")[#q.section.ms / #q.section.en]
  }
  v(4mm)
  if q.kind == "structured" {
    question(q, {
      structured-table(q)
      parts(q)
    })
  } else {
  question(q, {
    // The options row is placed over the top of the working space, so a
    // multiple-choice block is exactly as tall as a written one.
    if q.kind == "multiple_choice" { place(left, dy: 4mm, options(q)) }
    v(24mm)
  })
  }
}
