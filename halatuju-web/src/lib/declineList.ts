/**
 * Income S1b: which "I don't have this" reason list an ask's labels live under. The four optional
 * documents (EPF, the two bills, the school-leaving certificate) keep their own lists; every other
 * document reads `general`. A declined ask carries the list it was declined from (`declined_list`);
 * an open one is served its `decline_list`. An ask declined before S1b carries neither, and was
 * always one of the four, so its document type is the list.
 */
export function declineList(item: {
  params?: Record<string, unknown> | null
  decline_list?: string | null
  doc_type: string
}): string {
  const stored = item.params?.declined_list
  if (typeof stored === 'string' && stored) return stored
  return item.decline_list || item.doc_type
}
