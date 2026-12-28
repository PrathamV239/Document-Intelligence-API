import unittest

from app.services.document_processor import chunk_text_by_page


class DocumentQualityTests(unittest.TestCase):
    def test_chunks_keep_page_numbers(self):
        chunks = chunk_text_by_page(
            [(1, "First paragraph.\n\nSecond paragraph."), (2, "Third paragraph.")],
            chunk_size=20,
            chunk_overlap=5,
        )

        self.assertTrue(chunks)
        self.assertTrue(all("page" in chunk and "text" in chunk for chunk in chunks))
        self.assertIn(1, {chunk["page"] for chunk in chunks})
        self.assertIn(2, {chunk["page"] for chunk in chunks})

    def test_empty_pages_do_not_create_chunks(self):
        chunks = chunk_text_by_page([(1, ""), (2, "   ")])
        self.assertEqual(chunks, [])

    def test_heading_stays_with_following_list(self):
        chunks = chunk_text_by_page(
            [(5, "Hidden ways to reach recruiters\n1. Network\n2. Use referrals")],
            chunk_size=1000,
            chunk_overlap=100,
        )
        self.assertTrue(chunks)
        combined = " ".join(chunk["text"] for chunk in chunks)
        self.assertIn("Hidden ways to reach recruiters", combined)
        self.assertIn("Network", combined)
        self.assertIn("referrals", combined)


if __name__ == "__main__":
    unittest.main()
