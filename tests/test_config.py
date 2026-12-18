import unittest
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
from backend.app.config import Settings


class OpenAIConfigTests(unittest.TestCase):
    def test_azure_environment_names_and_chat_model_precedence(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            env = Path(directory) / '.env'
            env.write_text('OPENAI_BASE_URL=https://example.services.ai.azure.com/openai/v1/\n'
                           'OPENAI_CHAT_MODEL=gpt-4o\nOPENAI_MODEL=previous-model\n'
                           'OPENAI_EMBEDDING_MODEL=policy-embedding-deployment\n', encoding='utf-8')
            config = Settings(_env_file=env)
            self.assertEqual(config.chat_model, 'gpt-4o')
            self.assertEqual(config.openai_embedding_model, 'policy-embedding-deployment')
            self.assertEqual(config.openai_base_url, 'https://example.services.ai.azure.com/openai/v1/')

    def test_original_openai_model_variable_still_works(self):
        with patch.dict(os.environ, {}, clear=True):
            config = Settings(_env_file=None, openai_model='original-model')
            self.assertEqual(config.chat_model, 'original-model')


class SupabaseKeyTests(unittest.TestCase):
    def test_secret_key_is_not_sent_as_a_jwt(self):
        config = Settings(_env_file=None, supabase_secret_key='sb_secret_test_fixture',
                          supabase_service_role_key='')
        self.assertEqual(config.supabase_headers, {'apikey': 'sb_secret_test_fixture'})

    def test_legacy_jwt_keeps_bearer_compatibility(self):
        config = Settings(_env_file=None, supabase_secret_key='',
                          supabase_service_role_key='eyJ.synthetic.fixture')
        self.assertEqual(config.supabase_headers['Authorization'], 'Bearer eyJ.synthetic.fixture')

    def test_secret_key_takes_precedence_and_enables_readiness(self):
        config = Settings(_env_file=None, openai_api_key='test', database_url='test',
                          supabase_url='https://example.invalid',
                          supabase_secret_key='sb_secret_test_fixture',
                          supabase_service_role_key='eyJ.synthetic.fixture')
        self.assertTrue(config.ready)
        self.assertEqual(config.supabase_api_key, 'sb_secret_test_fixture')
