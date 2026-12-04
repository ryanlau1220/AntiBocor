#import "common.typ": *

#let data = json(bytes(sys.inputs.data))
#show: exam.with(data)

#title-block(data)

#for q in data.questions {
  if "section" in q {
    v(5mm)
    text(size: 11pt, weight: "bold")[#q.section.ms / #q.section.en]
  }
  v(4mm)
  if q.kind == "structured" {
    question(q, {
      structured-table(q)
      parts(q, with-answers: true)
      pad(left: 10mm)[
        #text(size: 8.5pt)[Beri markah bagi setiap bahagian; terima jawapan susulan yang betul berdasarkan jawapan bahagian terdahulu. / Award marks per part; accept correct follow-through from an earlier part's answer.]
      ]
    })
  } else if q.kind == "multiple_choice" {
    question(q, {
      options(q, key: q.key)
      pad(left: 10mm)[
        #text(weight: "bold")[Jawapan / Answer: #q.key · #q.answer] \
        #text(size: 8.5pt)[Beri #q.marks markah untuk pilihan yang betul. / Award #q.marks marks for the correct option.]
      ]
    })
  } else {
    question(q, pad(left: 10mm)[
      #text(weight: "bold")[Jawapan / Answer: #q.answer] \
      #if "working" in q and q.working.len() > 0 {
        for w in q.working [
          #text(size: 8.5pt)[#w.label.ms / #w.label.en: #w.text = #w.value (#w.marks)] \
        ]
      }
      #text(size: 8.5pt)[Beri #q.marks markah untuk jawapan betul dengan langkah kerja yang munasabah. / Award #q.marks marks for a correct answer with reasonable working.]
    ])
  }
}
