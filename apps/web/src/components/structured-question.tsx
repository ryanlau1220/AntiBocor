import type { RenderedPart, RenderedTable } from '@/client'
import { barHeights } from '@/lib/chart'
import { cn } from '@/lib/utils'

const PLOT = 96
const BAR = 44
const GAP = 24

function describe(table: RenderedTable) {
  return `${table.description.ms} ${table.description.en}`
}

function DataTable({ table }: { table: RenderedTable }) {
  return (
    <table className="w-full border-collapse text-[13px]">
      <caption className="sr-only">{describe(table)}</caption>
      <thead>
        <tr className="border-b border-border-strong bg-muted/40 text-left">
          <th scope="col" className="px-2 py-1 font-semibold">{table.label_header.ms} <span className="font-normal italic text-ink-soft">{table.label_header.en}</span></th>
          {table.columns.map((column) => (
            <th key={column.en} scope="col" className="px-2 py-1 text-center font-semibold">{column.ms} <span className="font-normal italic text-ink-soft">{column.en}</span></th>
          ))}
        </tr>
      </thead>
      <tbody>
        {table.rows.map((row) => (
          <tr key={row.label.en} className="border-b border-border last:border-0">
            <th scope="row" className="px-2 py-1 text-left font-normal">{row.label.ms} <span className="italic text-ink-soft">{row.label.en}</span></th>
            {row.cells.map((cell) => <td key={cell.name} className="px-2 py-1 text-center font-mono">{cell.value}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function BarChart({ table }: { table: RenderedTable }) {
  const values = table.rows.map((row) => Number(row.cells[0].value))
  const heights = barHeights(values, PLOT)
  const width = table.rows.length * (BAR + GAP) + GAP
  const column = table.columns[0]
  return (
    <figure className="max-w-sm">
      <figcaption className="text-xs">{column.ms} <span className="italic text-ink-soft">{column.en}</span></figcaption>
      <svg role="img" aria-label={describe(table)} viewBox={`0 0 ${width} ${PLOT + 40}`} className="w-full">
        <line x1={GAP / 2} y1={PLOT + 16} x2={width} y2={PLOT + 16} className="stroke-ink-soft" strokeWidth={1} />
        <line x1={GAP / 2} y1={12} x2={GAP / 2} y2={PLOT + 16} className="stroke-ink-soft" strokeWidth={1} />
        {table.rows.map((row, index) => {
          const x = GAP + index * (BAR + GAP)
          return (
            <g key={row.label.en}>
              <rect x={x} y={PLOT + 16 - heights[index]} width={BAR} height={heights[index]} className="fill-compromise-soft stroke-compromise" strokeWidth={1} />
              <text x={x + BAR / 2} y={PLOT + 12 - heights[index]} textAnchor="middle" className="fill-ink font-mono text-[10px]">{values[index]}</text>
              <text x={x + BAR / 2} y={PLOT + 30} textAnchor="middle" className="fill-ink-soft text-[9px]">{row.label.ms}</text>
            </g>
          )
        })}
      </svg>
    </figure>
  )
}

export function StructuredBody({ table, parts, showAnswer, answer }: { table: RenderedTable | null | undefined; parts: RenderedPart[]; showAnswer?: boolean; answer: (part: RenderedPart) => string }) {
  return (
    <div className="space-y-2 pt-1">
      {table && (table.display === 'bar_chart' ? <BarChart table={table} /> : <DataTable table={table} />)}
      <ol className="space-y-1.5">
        {parts.map((part) => (
          <li key={part.letter} className="grid grid-cols-[auto_1fr_auto] gap-x-2">
            <span className="font-semibold text-ink-soft">({part.letter})</span>
            <div>
              <p className="leading-snug text-ink">{part.prompt.ms}</p>
              <p className="leading-snug italic text-ink-soft">{part.prompt.en}</p>
              {showAnswer && <p className={cn('font-mono text-xs text-verified')}>{answer(part)}</p>}
            </div>
            <span className="font-mono text-[10.5px] text-muted-foreground">[{part.marks}]</span>
          </li>
        ))}
      </ol>
    </div>
  )
}
