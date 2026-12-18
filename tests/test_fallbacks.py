import unittest
import io
from unittest.mock import AsyncMock, patch
from backend.app.config import Settings
from backend.app.services.documents import extract_pdf_text, PDFValidationError
from backend.app.tools.retrieval import Retrieval, RelevanceScores, RelevanceScore
from tests.fixtures.make_policy import make_pdf
from tests.test_workflow import EVIDENCE


class PdfFallbackTests(unittest.TestCase):
    def test_text_and_sparse_pages(self):
        pages, review = extract_pdf_text(make_pdf())
        self.assertIsNone(review)
        self.assertEqual(pages[0]['page_number'], 1)
        self.assertIn('30-day', pages[0]['text'])
        from pypdf import PdfWriter
        writer, data = PdfWriter(), io.BytesIO()
        writer.add_blank_page(width=612, height=792)
        writer.write(data)
        pages, review = extract_pdf_text(data.getvalue())
        self.assertEqual(pages, [])
        self.assertIn('manual review', review)

    def test_corrupt_pdf_rejected(self):
        with self.assertRaises(PDFValidationError):
            extract_pdf_text(b'%PDF-broken')


class RerankFallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_unknown_ids_rejected(self):
        model = AsyncMock()
        model.ainvoke.return_value = RelevanceScores(scores=[RelevanceScore(id='invented', score=1)])
        with patch('backend.app.services.llm.create_chat_model') as factory:
            factory.return_value.with_structured_output.return_value = model
            with self.assertRaises(ValueError):
                await Retrieval(None, None, Settings(_env_file=None)).model_rerank('waiting period', [EVIDENCE])

    async def test_fallback_filters_low_relevance(self):
        retrieval = Retrieval(None, None, Settings(_env_file=None, rerank_fallback='model'))
        retrieval._native_unavailable = True
        retrieval.model_rerank = AsyncMock(return_value=[{'id': EVIDENCE['id'], 'score': .1}])
        self.assertEqual(await retrieval.rerank('unrelated', [EVIDENCE]), [])
