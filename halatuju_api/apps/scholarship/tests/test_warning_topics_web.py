"""TD-798: the web half of the warning-topics guard (case 1048). `test_warning_topics` watches the API modules;
the serializer drops the `warning_topics` key, so no web file may name it. A later serializer change plus a web
read would otherwise pass unseen. No database."""
import re

from django.test import SimpleTestCase

from apps.scholarship.tests.source_walk import REPO_ROOT, _relative, walk_sources

WEB_SRC = REPO_ROOT / 'halatuju-web' / 'src'
#: The key, or a camelCase copy of it.
NAME = re.compile(r'warning_?topics', re.IGNORECASE)
WHY = 'the topic key is dropped by the serializer, so no web file may read it (TD-798)'
#: (pattern, floor): the floor is a little under what the walk found on 2026-12-15, so a moved tree fails loudly.
KINDS = (('*.tsx', 500), ('*.ts', 500), ('*.json', 3))


def offenders(sources):
    return sorted(rel for rel, text in sources if NAME.search(text))


class NoWebFileNamesTheTopicsTests(SimpleTestCase):
    def test_no_web_file_names_the_topics(self):
        sources = [(_relative(path), path.read_text(encoding='utf-8'))
                   for pattern, floor in KINDS for path in walk_sources(WEB_SRC, pattern, floor, WHY)]
        self.assertEqual(offenders(sources), [])

    def test_the_guard_fails_on_a_synthetic_web_reader(self):
        fake = [('halatuju-web/src/lib/x.ts', 'const t = doc.warning_topics'),
                ('halatuju-web/src/lib/y.ts', 'const t = doc.warningTopics'),
                ('halatuju-web/src/lib/z.ts', 'const t = doc.warnings')]
        self.assertEqual(offenders(fake), ['halatuju-web/src/lib/x.ts', 'halatuju-web/src/lib/y.ts'])
