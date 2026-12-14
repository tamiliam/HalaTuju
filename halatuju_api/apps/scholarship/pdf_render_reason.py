"""Why a PDF page could not be drawn, as a closed code (audit fix sprint 1, part 1.1a, 2026-12-14).

A render still answers None / [] on any failure. A caller that wants the reason passes an empty list as
``reason_out`` (`pdf_page_render.pdf_first_page_png`): at most one of these codes is put in it. It stays EMPTY for a
good render and for every failure that is not clearly one of the three (a damaged file above all), so "no code" keeps
the words the caller has always used. The list belongs to the one call: nothing is kept between documents. The raw
reason goes to the server log only, never into a code.
"""
import re
from typing import Optional

#: The file opens only with a password.
PDF_PASSWORD = 'pdf_password'
#: Our own safety gate refused the file. It may be genuine; its identity is still unproven.
PDF_GATE_REFUSED = 'pdf_gate_refused'
#: Our renderer had no free slot, could not start, or ran out of its time: our fault, not the file's.
PDF_RENDER_BUSY = 'pdf_render_busy'
CODES = (PDF_PASSWORD, PDF_GATE_REFUSED, PDF_RENDER_BUSY)

#: How `pdf_render_copy.render_route` ends a refusal when pdfium gave no copy of a file that was saved again.
NO_COPY = '(no pdfium copy)'
#: A refusal starts with its exception's class name (`pdf_render_check.render_refusal`). pypdf raises this one when
#: the empty password does not open the file.
_PASSWORD = re.compile(r'FileNotDecryptedError: ')
#: ``OverBudget`` is raised by the gate alone. Its other refusals share ``ValueError`` with pypdf and Python, or
#: (``Refused``) also cover content that is simply broken, so only a feature or size we do not allow counts.
_GATE = re.compile(r'OverBudget: |(?:Refused|ValueError): an? [\w ]+ outside the (?:whitelist|render bounds)\b')


def refusal_code(reason: Optional[str]) -> Optional[str]:
    """The code of a refused route's ``reason``, or None when it is not clearly a password or the gate."""
    reason = reason or ''
    if reason.endswith(NO_COPY):        # the gate, or pdfium failing on the file: either, so no code
        return None
    if _PASSWORD.match(reason):
        return PDF_PASSWORD
    return PDF_GATE_REFUSED if _GATE.match(reason) else None
