import unittest
from unittest.mock import patch

from fastapi import Request
from fastapi.testclient import TestClient

from app.auth import verify_google_token
from app.main import app
from app.services.supabase_store import SupabasePersistenceError


class CrossAccountDocumentAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.account_a_id = "account-a"
        cls.account_b_id = "account-b"
        cls.document_a_id = "11111111-1111-1111-1111-111111111111"

    def setUp(self):
        self.a_state = {
            "document_id": self.document_a_id,
            "filename": "account-a.pdf",
            "chunks": ["A private chunk"],
        }

        async def fake_auth(request: Request):
            token = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
            if token not in (self.account_a_id, self.account_b_id):
                raise PermissionError("Invalid test token")
            return {"sub": token}

        app.dependency_overrides[verify_google_token] = fake_auth

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_account_b_cannot_query_download_or_delete_account_a_document(self):
        def get_document(document_id: str, user_id: str):
            if document_id == self.document_a_id and user_id == self.account_a_id:
                return {
                    "id": self.document_a_id,
                    "filename": self.a_state["filename"],
                }
            return None

        def download_document(document_id: str, user_id: str):
            raise SupabasePersistenceError("Document not owned by user")

        def delete_document(document_id: str, user_id: str):
            return False

        with (
            patch.dict("os.environ", {"PERSISTENCE_BACKEND": "supabase"}),
            patch("app.routers.ask.supabase_store.get_document_by_id", side_effect=get_document),
            patch("app.routers.documents.supabase_store.download_document", side_effect=download_document),
            patch("app.routers.documents.supabase_store.delete_document_by_id", side_effect=delete_document),
        ):
            headers = {"Authorization": f"Bearer {self.account_b_id}"}

            query = self.client.post(
                "/ask",
                headers=headers,
                json={"question": "Show A's private content", "document_id": self.document_a_id},
            )
            download = self.client.get(
                f"/documents/{self.document_a_id}/download",
                headers=headers,
            )
            delete = self.client.delete(
                f"/documents/{self.document_a_id}",
                headers=headers,
            )

        self.assertEqual(query.status_code, 404)
        self.assertEqual(download.status_code, 404)
        self.assertEqual(delete.status_code, 404)
        self.assertEqual(
            self.a_state,
            {
                "document_id": self.document_a_id,
                "filename": "account-a.pdf",
                "chunks": ["A private chunk"],
            },
        )
        print(
            "Cross-account statuses:",
            f"query={query.status_code}",
            f"download={download.status_code}",
            f"delete={delete.status_code}",
        )


if __name__ == "__main__":
    unittest.main()
