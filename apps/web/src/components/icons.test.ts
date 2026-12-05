import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { ApprovalIcon, AuthorIcon, BatchIcon, CandidateIcon, CentreIcon, CompileIcon, DetectIcon, DuplicateIcon, EvidenceIcon, LanguageIcon, LeadIcon, LeakIcon, ModelOffIcon, PaperIcon, PdfIcon, RecoverIcon, RefusalIcon, ReplacementIcon, ReserveIcon, ResetIcon, ResitIcon, ScopeIcon, UncertainIcon, VaultIcon, CodeIcon, CurriculumIcon, DistributionIcon, FamilyIcon, MarkingSchemeIcon, MessageIcon, NetworkSheetIcon, QuestionIcon, ReadIcon, RecordIcon, RemoveIcon, SourcesIcon } from './icons'

const icons = { ApprovalIcon, AuthorIcon, BatchIcon, CandidateIcon, CentreIcon, CompileIcon, DetectIcon, DuplicateIcon, EvidenceIcon, LanguageIcon, LeadIcon, LeakIcon, ModelOffIcon, PaperIcon, PdfIcon, RecoverIcon, RefusalIcon, ReplacementIcon, ReserveIcon, ResetIcon, ResitIcon, ScopeIcon, UncertainIcon, VaultIcon, CodeIcon, CurriculumIcon, DistributionIcon, FamilyIcon, MarkingSchemeIcon, MessageIcon, NetworkSheetIcon, QuestionIcon, ReadIcon, RecordIcon, RemoveIcon, SourcesIcon }

describe('brand icons', () => {
  for (const [name, Icon] of Object.entries(icons)) {
    it(`${name} renders a stroked 24x24 svg with content`, () => {
      const html = renderToStaticMarkup(createElement(Icon))
      expect(html.match(/<svg/g)).toHaveLength(1)
      expect(html).toContain('stroke-width="2"')
      expect(html).toContain('stroke="currentColor"')
      expect(html).toContain('viewBox="0 0 24 24"')
      expect(html).toMatch(/<svg[^>]*>.+<\/svg>/)
      expect(renderToStaticMarkup(createElement(Icon, { 'aria-hidden': 'true' }))).toContain('aria-hidden="true"')
    })
  }
})
