/**
 * The small line icons of the case header (facts line, Contact box, Record button, step arrows).
 * Inline SVG on purpose: no icon library is installed, and the officer route is near its budget.
 * Every icon is decorative (`aria-hidden`); the control or fact that holds it carries the name.
 */
import type { ReactNode } from 'react'

export type HeaderIconName =
  | 'card' | 'pin' | 'send' | 'calendar' | 'person' | 'mail' | 'pencil' | 'phone' | 'chevronLeft' | 'chevronRight'

const PATHS: Record<HeaderIconName, ReactNode> = {
  card: (<><rect x="3" y="5" width="18" height="14" rx="2" /><circle cx="9" cy="11" r="2" /><path d="M6 16c.6-1.6 1.8-2.4 3-2.4s2.4.8 3 2.4M15 10h3M15 14h3" /></>),
  pin: (<><path d="M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0C18.5 15.4 12 21 12 21Z" /><circle cx="12" cy="10" r="2.4" /></>),
  send: (<path d="m21 3-9.5 18-2.3-7.7L1.5 11 21 3Zm0 0L9.2 13.3" />),
  calendar: (<><rect x="3.5" y="5" width="17" height="15" rx="2" /><path d="M3.5 10h17M8 3v4M16 3v4" /></>),
  person: (<><circle cx="12" cy="8" r="3.5" /><path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5" /></>),
  mail: (<><rect x="3" y="5.5" width="18" height="13" rx="2" /><path d="m3.5 7 8.5 6.5L20.5 7" /></>),
  pencil: (<path d="M4 20h4L19 9a2.1 2.1 0 0 0-3-3L5 17l-1 3Zm9-12 3 3" />),
  phone: (<path d="M6.5 3.5h3l1.5 4-2 1.3a11 11 0 0 0 5.2 5.2l1.3-2 4 1.5v3a2 2 0 0 1-2 2A15.5 15.5 0 0 1 4.5 5.5a2 2 0 0 1 2-2Z" />),
  chevronLeft: (<path d="m14.5 5.5-6 6.5 6 6.5" />),
  chevronRight: (<path d="m9.5 5.5 6 6.5-6 6.5" />),
}

export function HeaderIcon({ name, className = 'h-4 w-4' }: { name: HeaderIconName; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={`shrink-0 ${className}`} fill="none" stroke="currentColor"
      strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      {PATHS[name]}
    </svg>
  )
}
