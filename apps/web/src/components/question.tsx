import katex from 'katex'
import { useMemo } from 'react'
import type { QuestionInstance } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'
import { StructuredBody } from './structured-question'

/** KaTeX output for math produced by the server's typed expression renderer. */
export function MathBlock({ latex, className, display }: { latex: string; className?: string; display?: boolean }) {
  const html = useMemo(() => katex.renderToString(latex, { throwOnError: false, displayMode: Boolean(display) }), [latex, display])
  return <span className={cn('inline-block', className)} dangerouslySetInnerHTML={{ __html: html }} />
}

export function answerText(item: Pick<QuestionInstance, 'answer' | 'answer_unit'>) {
  const unit = item.answer_unit
  if (!unit) return item.answer
  if (unit === 'RM') return `RM ${item.answer}`
  return unit === '%' ? `${item.answer}%` : `${item.answer} ${unit}`
}

const OPTION_LABELS = ['A', 'B', 'C', 'D'] as const
export function Question({ item, number, showAnswer, compact, tone }: { item: QuestionInstance; number?: number; showAnswer?: boolean; compact?: boolean; tone?: 'exposed' }) {
  const t = useT()
  return (
    <div className={cn('grid grid-cols-[auto_1fr_auto] gap-x-3 gap-y-1', compact ? 'text-[13px]' : 'text-sm', tone === 'exposed' && 'rounded-md bg-compromise-soft/60 p-2 ring-1 ring-compromise/30')}>
      <span className="font-display text-base font-semibold text-ink-soft">{number !== undefined ? `${number}.` : ''}</span>
      <div className="min-w-0 space-y-0.5">
        <p lang="ms" className="leading-snug text-ink">{item.prompt.ms}</p>
        <p lang="en" className="leading-snug italic text-ink-soft">{item.prompt.en}</p>
        {item.math && <div className="text-center text-ink [&_.katex-display]:my-1.5"><MathBlock latex={item.math.latex} display /></div>}
        {item.kind === 'multiple_choice' && (
          <ol aria-label={t.question.options} className="grid grid-cols-2 gap-x-4 pt-1 sm:grid-cols-4">
            {item.options.map((value, index) => {
              const label = OPTION_LABELS[index]
              const keyed = showAnswer && label === item.key
              return (
                <li key={label} className={cn('flex items-baseline gap-1.5', keyed ? 'font-semibold text-verified' : 'text-ink')}>
                  <span className={cn('font-mono text-[11px]', !keyed && 'text-muted-foreground')}>{label}</span>
                  {answerText({ answer: value, answer_unit: item.answer_unit })}
                </li>
              )
            })}
          </ol>
        )}
        {item.kind === 'structured' && <StructuredBody table={item.table} parts={item.parts} showAnswer={showAnswer} answer={(part) => `${t.question.answer} ${answerText({ answer: part.answer, answer_unit: part.answer_unit })}`} />}
        {showAnswer && item.kind !== 'structured' && <p className="font-mono text-xs text-verified">{t.question.answer} {item.kind === 'multiple_choice' ? `${item.key} · ` : ''}{answerText(item)}</p>}
      </div>
      <span className="font-mono text-[10.5px] whitespace-nowrap text-muted-foreground">[{item.marks}]</span>
    </div>
  )
}
