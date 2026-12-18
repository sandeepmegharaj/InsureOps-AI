import unittest
from backend.ingest_pc_catalogs import read_catalogs

class CatalogIngestionTests(unittest.TestCase):
    def test_four_catalogs_and_forty_eight_policy_records(self):
        catalogs = read_catalogs()
        self.assertEqual(len(catalogs), 4)
        self.assertEqual(sum(len(c['chunks']) for c in catalogs), 48)
        ids = [c['id'] for catalog in catalogs for c in catalog['chunks']]
        self.assertEqual(len(set(ids)), 48)
        for catalog in catalogs:
            self.assertEqual([c['line'] for c in catalog['chunks']], list(range(2, 14)))
            self.assertTrue(all('FICTIONAL' in c['text'] for c in catalog['chunks']))
            self.assertTrue(catalog['storage_path'].startswith('pc-catalogs/'))
