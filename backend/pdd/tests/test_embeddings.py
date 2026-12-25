from datetime import date
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings

from pdd.models import LawReference


@override_settings(OPENAI_API_KEY="test-key")
class ContextEmbeddingTests(TestCase):
    def test_changed_parent_refreshes_child_vector(self):
        fields = dict(article_number="44", title="Аварийная сигнализация", last_updated=date(2026, 1, 1),
                      source_url="https://old.adilet.zan.kz/rus/docs/V2300033003")
        parent = LawReference.objects.create(**fields, paragraph="p", text="44. Сигнализация включается:",
                                            source_order=1, source_hash="first")
        child = LawReference.objects.create(**fields, paragraph="c", text="3) при движении задним ходом;",
                                           source_order=2, source_hash="child")
        with patch("pdd.services.embedding_service.OpenAIEmbeddingService.embed_many") as embed:
            embed.side_effect = lambda texts: [[1.0] * 768 for _ in texts]
            call_command("build_embeddings")
            self.assertIn(parent.text, embed.call_args.args[0][1])
            call_command("build_embeddings")
            self.assertEqual(embed.call_count, 1)
            parent.text = "44. Аварийная световая сигнализация включается:"
            parent.source_hash = "second"
            parent.save(update_fields=["text", "source_hash"])
            call_command("build_embeddings")
            texts = embed.call_args.args[0]
            self.assertEqual(len(texts), 2)
            self.assertIn(parent.text, texts[1])
            self.assertIn(child.text, texts[1])
