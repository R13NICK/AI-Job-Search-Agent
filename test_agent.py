import json
import unittest
from unittest.mock import patch
import agent as a


class Tests(unittest.TestCase):
    def test_demo(self):
        with patch.object(a, 'DATA', a.Path('private')):
            self.assertEqual([(r['score'],r['action']) for r in a.run(False)],
                             [(10, 'Shortlist'), (8, 'Verify')])

    def test_salary(self):
        floors = {'AED':470000,'INR':7000000,'EUR':95000}
        for s, expected in [('AED 42,000-50,000/month','meets'),('EUR 80k-110k/year','overlap'),
                            ('35-55 LPA','below'),('Competitive','unknown')]:
            self.assertEqual(a.pay_status(s,floors), expected)

    def test_visa(self):
        for s, label in [('Visa sponsorship is not available','no'), ('We sponsor visas','yes'),
                         ('Sponsorship may be possible','review'), ('Remote','unknown'),
                         ('No sponsorship. Visa sponsorship available.','review')]:
            self.assertEqual(a.sponsorship(s)[0],label)

    def test_url(self):
        self.assertEqual(a.canonical('https://example.org/?utm_campaign=a&id=32#x'),'https://example.org?id=32')
        with self.assertRaises(ValueError):
            a.canonical('javascript:alert(1)')

    def test_sheet(self):
        self.assertTrue(a.safe(' =1+1').startswith("'"))

    @patch('agent.fetch')
    def test_ai(self, fetch):
        fetch.return_value={'response':json.dumps(dict(score=8.5,matched='AI',gaps='sales'))}
        self.assertEqual(a.match('AI','AI sales',[],'local')[0],8.5)
        fetch.return_value={'response':'{"score":15}'}
        with self.assertRaises(ValueError):
            a.match('cv','jd',[],'local')

    @patch('agent.fetch')
    def test_boards(self, fetch):
        fetch.return_value={'jobs':[dict(title='VP',absolute_url='https://example.org',content='&lt;b&gt;AI&lt;/b&gt;')]}
        self.assertEqual(next(a.discover('greenhouse','example'))['description'],'AI')
        fetch.return_value={'jobs':[dict(title='VP',jobUrl='https://example.org',compensation={'compensationTierSummary':'90-95 LPA'})]}
        self.assertEqual(next(a.discover('ashby','example'))['salary'],'90-95 LPA')
