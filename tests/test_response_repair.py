from pathlib import Path
import os
import unittest
from datetime import date
from unittest.mock import patch, Mock
from wushiland.llm import ResponseFormatError
from wushiland.agent import generate, load
from wushiland.trend_review import assess_trends, load_trend_evidence


class RepairTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"WUSHILAND_EVIDENCE_DIR": str(Path(__file__).parent / "fixtures")})
        env.start()
        self.addCleanup(env.stop)

    def test_null_idea_preserves_valid_assessment(self):
        packet=load_trend_evidence(date(2026,11,13),[]); c=packet['candidates'][0]
        proposal={'candidate_id':c['id'],'decision':'watch','reason':'Insufficient evidence.',
                  'product':None,'adaptation_concept':None,'next_step':'Review source.', 'evidence_urls':c['evidence_urls']}
        review=assess_trends(packet,load('products'),lambda _: [proposal],[])[0]
        self.assertEqual(review['review_mode'],'Model recommendation')
        self.assertEqual(review['adaptation_concept'],'')

    def test_format_error_retried_once(self):
        planner=Mock(side_effect=ResponseFormatError('Malformed JSON'),spec=[])
        result=generate(date(2026,11,13),as_of=date(2026,11,13),planner=planner)
        self.assertEqual(planner.call_count,2)
        self.assertEqual(result['mode'],'Templates')
        self.assertTrue(any('Retrying malformed' in t for t in result['trace']))


if __name__ == '__main__':
    unittest.main()
