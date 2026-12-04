'use client'

import { useState } from 'react'
import { useT } from '@/lib/i18n'
// Its words (`documentsTab.sample.*`) ride in the Documents slice; every path here is a lazy chunk.
import '@/lib/messagesDocuments'
import Sheet from '@/components/Sheet'
import { samplesFor, samplePath } from '@/lib/docSamples'

/**
 * H8: "See a sample" on a document card, and the viewer it opens (the approved mock_4: a sheet
 * from the bottom with the drawing, a short caption and a Close button).
 *
 * The drawing is a picture of a made-up document. It is never sent anywhere. Tap the picture to
 * enlarge it (it then scrolls sideways); tap again to fit the screen. Renders nothing for a
 * document type that has no sample.
 */
export function DocSample({ docType, kind, className = '' }: {
  docType: string
  /** The results kind for `higher_results` ('stpm' | 'matric'); anything else is ignored. */
  kind?: string | null
  className?: string
}) {
  const { t } = useT()
  const [open, setOpen] = useState(false)
  const names = samplesFor(docType, kind)
  if (names.length === 0) return null
  const typeName = t(`scholarship.docs.type.${docType}`)
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} data-sample-link={docType}
        className={`inline-flex min-h-11 items-center text-sm font-medium text-primary-600 underline hover:text-primary-700 ${className}`}>
        {t('documentsTab.sample.link')}
      </button>
      <SampleViewer open={open} names={names} typeName={typeName} title={t('documentsTab.sample.title', { type: typeName })}
        alt={t('documentsTab.sample.alt', { type: typeName })} onClose={() => setOpen(false)} />
    </>
  )
}

/** "Identity card (IC)" -> "identity card (IC)" and "Photo" -> "photo", but "EPF statement" and "SPM results slip" stay. */
function inSentence(typeName: string): string {
  return /^[A-Z][a-z]/.test(typeName) ? typeName.charAt(0).toLowerCase() + typeName.slice(1) : typeName
}

const CHECK_POINTS = [1, 2, 3, 4]

/** One sample: (when there are several) its own heading, the picture with its zoom, and its own check list. */
function SamplePart({ name, alt, many, zoomed, onToggle }: {
  name: string; alt: string; many: boolean; zoomed: boolean; onToggle: () => void
}) {
  const { t } = useT()
  const part = many ? t(`documentsTab.sample.part.${name}`) : ''
  // A part heading (h3) sits above it when there are several, so the check heading drops a level.
  const CheckHeading = many ? 'h4' : 'h3'
  return (
    <section className={many ? 'mt-4' : ''} data-sample-part={name}>
      {many && (
        <h3 className="mb-2 text-sm font-semibold text-ground-900" data-testid="sample-part">{part}</h3>
      )}
      <button type="button" onClick={onToggle} data-testid="sample-zoom"
        aria-label={t(zoomed ? 'documentsTab.sample.shrink' : 'documentsTab.sample.enlarge')}
        className="block w-full overflow-auto rounded-lg border border-ground-300 p-0">
        <img src={samplePath(name)} alt={many ? `${alt} (${part})` : alt} className="block h-auto max-w-none"
          style={{ width: zoomed ? '220%' : '100%' }} />
      </button>
      <p className="mt-2 text-xs text-ground-500">{t('documentsTab.sample.zoomHint')}</p>
      <CheckHeading className="mt-4 text-sm font-semibold text-ground-800" data-testid="sample-check-heading">
        {t('documentsTab.sample.checkHeading')}
      </CheckHeading>
      <ol className="mt-1 list-decimal space-y-0.5 pl-5 text-sm text-ground-700" data-testid="sample-check-list">
        {CHECK_POINTS.map((n) => <li key={n}>{t(`documentsTab.sample.check.${name}.p${n}`)}</li>)}
      </ol>
    </section>
  )
}

function SampleViewer({ open, names, typeName, title, alt, onClose }: {
  open: boolean; names: string[]; typeName: string; title: string; alt: string; onClose: () => void
}) {
  const { t } = useT()
  // Which pictures are enlarged, by sample name. Closing puts them all back.
  const [zoomed, setZoomed] = useState<Record<string, boolean>>({})
  const close = () => { setZoomed({}); onClose() }
  const many = names.length > 1
  // The shared Sheet: a bottom sheet on a phone, Escape and the backdrop close it, the page stays still.
  return (
    <Sheet open={open} onClose={close} title={title} testId="sample-viewer"
      footer={
        <button type="button" onClick={close} data-testid="sample-close"
          className="min-h-11 w-full rounded-xl bg-brand-fill px-4 py-2.5 text-sm font-semibold text-brand-fill-ink hover:bg-brand-fill-hover">
          {t('documentsTab.sample.close')}
        </button>
      }>
      {many && (
        <p className="text-sm font-medium text-ground-800" data-testid="sample-either">{t('documentsTab.sample.either')}</p>
      )}
      {names.map((name) => (
        <SamplePart key={name} name={name} alt={alt} many={many} zoomed={!!zoomed[name]}
          onToggle={() => setZoomed((z) => ({ ...z, [name]: !z[name] }))} />
      ))}
      <p className="mt-3 text-sm text-ground-600" data-testid="sample-caption">
        {t('documentsTab.sample.caption', { type: inSentence(typeName) })}
      </p>
    </Sheet>
  )
}
