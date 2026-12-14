"""Request #90: the card points are internal. The officer detail serves the verdict and the stored verdict
snapshot without any ``points`` key; the cached verdict and the stored snapshot keep theirs."""
from django.test import TestCase

from apps.scholarship.serializers_admin import AdminApplicationDetailSerializer
from apps.scholarship.tests.factories import make_application, make_student


def _points_paths(value, path=''):
    out = []
    if isinstance(value, dict):
        for k, v in value.items():
            if k == 'points':
                out.append(f'{path}.points')
            out += _points_paths(v, f'{path}.{k}')
    elif isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            out += _points_paths(v, f'{path}[{i}]')
    return out


SNAPSHOT = [
    {'fact': 'identity', 'status': 'verified', 'evidence': [], 'unresolved': [], 'band': 'certain', 'points': 0,
     'waiting': False},
    {'fact': 'pathway', 'status': 'gap', 'evidence': [], 'unresolved': [], 'band': 'unverifiable', 'points': 18,
     'waiting': False},
]


class VerdictPointsDoorTests(TestCase):
    def _app(self):
        return make_application('shortlisted', student=make_student(name='ANIS A/P RAMAN'),
                                income_route='', income_earner='')

    def test_the_served_verdict_has_no_points_and_the_cached_one_keeps_them(self):
        app = self._app()
        ser = AdminApplicationDetailSerializer()
        cached = ser._verdict(app)
        self.assertTrue(_points_paths(cached))    # the engine still scores internally
        served = ser.get_verdict(app)
        self.assertEqual(_points_paths(served), [])
        self.assertTrue(_points_paths(ser._verdict(app)))    # the shared cache was not mutated
        self.assertEqual([f['fact'] for f in served], [f['fact'] for f in cached])

    def test_the_whole_officer_detail_has_no_card_points_outside_the_income_proof_check(self):
        app = self._app()
        app.ai_verdict_snapshot = SNAPSHOT
        data = AdminApplicationDetailSerializer(app).data
        left = [p for p in _points_paths(dict(data)) if 'income_proof_check' not in p]
        self.assertEqual(left, [])

    def test_the_served_snapshot_has_no_points_and_the_stored_one_keeps_them(self):
        app = self._app()
        app.ai_verdict_snapshot = SNAPSHOT
        app.save()
        data = AdminApplicationDetailSerializer(app).data
        self.assertEqual(_points_paths(data['ai_verdict_snapshot']), [])
        self.assertEqual([f['status'] for f in data['ai_verdict_snapshot']], ['verified', 'gap'])
        app.refresh_from_db()
        self.assertEqual(app.ai_verdict_snapshot[1]['points'], 18)
        self.assertEqual(SNAPSHOT[1]['points'], 18)
