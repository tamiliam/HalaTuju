/**
 * The real English `t` for pure-helper and component tests that pin WORDS (request #90 P2d1: the
 * cockpit rows must read like mock v2). Looks the dotted key up in en.json, returns the key when it
 * is missing (like the app's `t`, so `tOr` fallbacks behave), and fills flat `{var}` params.
 */
import en from '@/messages/en.json'

export function tEn(key: string, params?: Record<string, string>): string {
  let node: unknown = en
  for (const part of key.split('.')) {
    node = node && typeof node === 'object' ? (node as Record<string, unknown>)[part] : undefined
  }
  if (typeof node !== 'string') return key
  return node.replace(/\{(\w+)\}/g, (m, k: string) => (params && k in params ? params[k] : m))
}
