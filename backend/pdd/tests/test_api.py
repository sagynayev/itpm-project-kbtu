from datetime import date
from pathlib import PurePosixPath

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from pdd.models import LawReference, LearnerProfile, Question
from pdd.services.learning_materials import sign_images


User = get_user_model()


class QuestionAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="learner", password="strong-pass-123")
        LearnerProfile.objects.create(user=self.user)
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        self.reference = LawReference.objects.create(
            article_number="demo-1",
            title="Приоритет на перекрёстке",
            text="Демонстрационный текст: приоритет на перекрёстке определяется тестовым пунктом.",
            source_url="https://old.adilet.zan.kz/rus/docs/V2300033003#demo-1",
            last_updated=date(2026, 1, 1),
        )

    def test_answer_is_grounded_in_reference(self):
        response = self.client.post(
            "/api/questions/",
            {"question": "Как определяется приоритет на перекрёстке?"},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "answered")
        self.assertEqual(response.data["official_clause"]["id"], self.reference.id)
        self.assertEqual(response.data["guardrail"]["decision"], "allow")

    def test_unknown_question_returns_no_source(self):
        response = self.client.post(
            "/api/questions/",
            {"question": "Совсем посторонний запрос"},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "no_source")
        self.assertIsNone(response.data["official_clause"])

    @override_settings(OPENAI_API_KEY="")
    def test_thread_carries_context_and_keeps_ordered_messages(self):
        first = self.client.post(
            "/api/questions/", {"question": "Как определяется приоритет на перекрёстке?"}, format="json",
        )
        thread_id = first.data["thread_id"]
        separate = self.client.post("/api/questions/", {"question": "Почему?"}, format="json")
        greeting = self.client.post(
            "/api/questions/", {"question": "Спасибо!", "thread_id": thread_id}, format="json",
        )
        reply = self.client.post(
            "/api/questions/", {"question": "Почему?", "thread_id": thread_id}, format="json",
        )

        self.assertEqual(first.data["question_id"], thread_id)
        self.assertNotEqual(separate.data["thread_id"], thread_id)
        self.assertEqual(separate.data["status"], "no_source")
        self.assertEqual(greeting.data["status"], "info")
        self.assertEqual(greeting.data["guardrail"]["attempts"], 0)
        self.assertEqual(reply.data["thread_id"], thread_id)
        self.assertEqual(reply.data["official_clause"]["id"], self.reference.id)
        history = self.client.get("/api/questions/")
        self.assertEqual([item["id"] for item in history.data], [thread_id, separate.data["thread_id"]])
        messages = self.client.get(f"/api/questions/{thread_id}/")
        self.assertEqual(
            [item["id"] for item in messages.data],
            [first.data["question_id"], greeting.data["question_id"], reply.data["question_id"]],
        )

    def test_cannot_read_or_continue_someone_elses_thread(self):
        someone = User.objects.create_user(username="other-learner")
        thread = Question.objects.create(user=someone, text="Вопрос другого пользователя")

        self.assertEqual(self.client.get(f"/api/questions/{thread.pk}/").status_code, 404)
        result = self.client.post(
            "/api/questions/", {"question": "А если так?", "thread_id": thread.pk}, format="json",
        )
        self.assertEqual(result.status_code, 404)
        self.assertFalse(thread.replies.exists())

    def test_question_requires_authentication(self):
        self.client.credentials()
        response = self.client.post(
            "/api/questions/",
            {"question": "Как определяется приоритет?"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_profile_can_be_updated(self):
        response = self.client.patch(
            "/api/profile/",
            {"display_name": "Алимжан", "experience_level": "intermediate", "avatar": "confident"},
            format="json",
        )
        self.assertEqual(self.client.get("/api/profile/").data["avatar"], "confident")
        invalid = self.client.patch("/api/profile/", {"avatar": "arbitrary"}, format="json")
        self.assertEqual(invalid.status_code, 400)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["display_name"], "Алимжан")
        self.assertEqual(response.data["experience_level"], "intermediate")

    def test_user_can_rate_own_answer(self):
        answer_response = self.client.post(
            "/api/questions/",
            {"question": "Как определяется приоритет на перекрёстке?"},
            format="json",
        )
        response = self.client.post(
            "/api/feedback/",
            {"answer_id": answer_response.data["id"], "helpful": True, "comment": ""},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["helpful"])


class PublicStatsTests(APITestCase):
    def test_stats_are_public(self):
        response = self.client.get("/api/public/stats/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["source"], "ИПС Әділет")
        self.assertEqual(response.data["guardrail_mode"], "official-source-only")


class PublicSignImageTests(APITestCase):
    def test_variants_have_local_images(self):
        LawReference.objects.create(
            article_number="199",
            paragraph="z722",
            title="Глава 5. Информационно-указательные знаки",
            text='5.10.8, 5.10.9 "Выезд на дорогу с полосой для велосипедистов".',
            source_url="https://old.adilet.zan.kz/rus/docs/V2300033003#z722",
            last_updated=date(2026, 11, 3),
        )
        response = self.client.get("/api/public/signs/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["signs"][0]["images"], [
            {"code": "5.10.8", "url": "/sign-images/166.jpg"},
            {"code": "5.10.9", "url": "/sign-images/167.jpg"},
        ])

    def test_every_mapped_image_is_in_frontend_public_directory(self):
        directory = settings.BASE_DIR.parent / "frontend" / "public" / "sign-images"
        missing = [
            code for code, path in sign_images().items()
            if not (directory / PurePosixPath(path).name).is_file()
        ]
        self.assertEqual(missing, [])

