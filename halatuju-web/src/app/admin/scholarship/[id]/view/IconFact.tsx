'use client'

/**
 * ONE FACT ON THE CASE HEADER'S FACTS LINE: an icon, then its value. The icon names the fact
 * ("Born", "Submitted"…) in a small bubble.
 *
 * ⚠ THE NAME IS REACHABLE BY TAP, the same way as `VerifiedTick` (mobile-standard.md rule 4): the icon
 * is a button, a tap (or click, or Enter) opens the bubble, and a second tap, a tap elsewhere, Escape or
 * moving focus on closes it. `title` stays for a desktop mouse. No hover handler, so a tap's
 * compatibility mouseenter cannot open-and-shut it. Not built on InfoTip on purpose: that one ships on
 * the student routes; this one only on the officer's.
 */
import { useEffect, useRef, useState, type ReactNode } from 'react'

import { HeaderIcon, type HeaderIconName } from './HeaderIcons'

export function IconFact({ icon, label, children, testId }: {
  icon: HeaderIconName
  /** The fact's name: the bubble, the `title` and the button's accessible name. */
  label: string
  children: ReactNode
  testId?: string
}) {
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLSpanElement>(null)

  useEffect(() => {
    if (!open) return
    const outside = (e: Event) => { if (!root.current?.contains(e.target as Node)) setOpen(false) }
    const escape = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  return (
    <span ref={root} className="relative inline-flex items-center gap-1" data-testid={testId}>
      <button type="button" aria-expanded={open} aria-label={label}
        onClick={() => setOpen((v) => !v)} onBlur={() => setOpen(false)}
        className="inline-flex items-center justify-center rounded text-ground-400 hover:text-ground-600 max-md:min-h-11 max-md:min-w-11">
        <span title={label} className="inline-flex"><HeaderIcon name={icon} className="h-[17px] w-[17px]" /></span>
      </button>
      <span className="min-w-0 break-words">{children}</span>
      {open && (
        <span role="tooltip"
          className="absolute left-0 top-full z-30 mt-0.5 w-max max-w-[14rem] rounded-lg border border-ground-200 bg-ground-0 px-2.5 py-1.5 text-xs font-normal normal-case tracking-normal text-ground-700 shadow-lg">
          {label}
        </span>
      )}
    </span>
  )
}
