import re

from django.contrib.auth import authenticate
from django.conf import settings
from django.db import transaction
from django.db.models import F, Max, Prefetch, Q, Sum
from django.db.models.functions import Coalesce
from rest_framework.exceptions import NotFound
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Answer, AnswerCache, GuardrailLog, LawReference, LearnerProfile, Question
from .serializers import (
    AnswerSerializer,
    AnswerFeedbackSerializer,
    AskQuestionSerializer,
    QuestionHistorySerializer,
    RegisterSerializer,
    LearnerProfileSerializer,
    LawReferenceSerializer,
)
from .services.answer_service import AnswerRequest, GroundedAnswerService
from .services.conversation import is_follow_up, prepare_question
from .services.learning_materials import ADILET_URL, FEATURED_QUESTIONS, material_titles, public_references, sign_catalog


class HealthAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"status": "ok"})


class PublicStatsAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        references = LawReference.objects.filter(is_active=True)
        cache = AnswerCache.objects.all()
        model = settings.OPENAI_MODEL
        return Response(
            {
                "clauses": references.count(),
                "embedded_clauses": references.filter(
                    embedding__isnull=False,
                    embedding_model=settings.OPENAI_EMBEDDING_MODEL,
                    embedded_source_hash=F("source_hash"),
                ).count(),
                "cache_entries": cache.count(),
                "indexed_with_context_version": references.filter(
                    embedding__isnull=False, embedding_model=settings.OPENAI_EMBEDDING_MODEL,
                    embedded_source_hash=F("source_hash"),
                ).exclude(embedding_context_hash="").count(),
                "cache_hits": cache.aggregate(value=Sum("hit_count"))["value"] or 0,
                "source": "ИПС Әділет",
                "source_url": ADILET_URL,
                "last_updated": references.aggregate(value=Max("last_updated"))["value"],
                "guardrail_mode": "official-source-only",
                "retrieval_mode": "hybrid-pgvector",
                "generation_model": model if settings.OPENAI_API_KEY and re.fullmatch(r"gpt-[\w.-]+", model) else None,
                "pipeline_version": settings.PDD_PIPELINE_VERSION,
            }
        )


class MaterialsAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        references = public_references()
        section = request.query_params.get("section")
        if section:
            clauses = list(references.filter(title=section).defer("embedding"))
            if not clauses:
                raise NotFound("Раздел ПДД не найден.")
            return Response({"title": section, "clauses": LawReferenceSerializer(clauses, many=True).data})

        available = set(references.filter(paragraph__in=[
            anchor for _, anchor in FEATURED_QUESTIONS
        ]).values_list("paragraph", flat=True))
        return Response({
            "sections": material_titles(),
            "featured": [question for question, anchor in FEATURED_QUESTIONS if anchor in available],
            "source_url": ADILET_URL,
            "last_updated": references.aggregate(value=Max("last_updated"))["value"],
        })


class RoadSignsAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"signs": list(sign_catalog()), "source_url": f"{ADILET_URL}#z837"})


class RegisterAPIView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "username": user.username}, status=status.HTTP_201_CREATED)


class LoginAPIView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        user = authenticate(
            request=request,
            username=request.data.get("username", ""),
            password=request.data.get("password", ""),
        )
        if user is None:
            return Response({"detail": "Invalid credentials."}, status=status.HTTP_400_BAD_REQUEST)
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "username": user.username})


class ProfileAPIView(APIView):
    def get(self, request):
        profile, _ = LearnerProfile.objects.get_or_create(user=request.user)
        return Response(LearnerProfileSerializer(profile).data)

    def patch(self, request):
        profile, _ = LearnerProfile.objects.get_or_create(user=request.user)
        serializer = LearnerProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class AnswerFeedbackAPIView(APIView):
    def post(self, request):
        serializer = AnswerFeedbackSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class QuestionAPIView(APIView):
    service_class = GroundedAnswerService
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "questions"

    def post(self, request):
        serializer = AskQuestionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        text = serializer.validated_data["question"]
        prepared, info = prepare_question(text)
        follow_up = info is None and is_follow_up(prepared)
        threads = Question.objects.filter(user=request.user, thread__isnull=True)
        thread = None
        previous_questions = ()
        previous_answer = ""
        if thread_id := serializer.validated_data.get("thread_id"):
            thread = threads.filter(pk=thread_id).first()
            if thread is None:
                raise NotFound("Диалог не найден.")
            last = Answer.objects.filter(
                Q(question=thread) | Q(question__thread=thread),
            ).exclude(status=Answer.Status.INFO).order_by("-question_id").first()
            follow_up = info is None and (follow_up or bool(last and last.status == Answer.Status.CLARIFICATION))
            if follow_up:
                previous_questions = _recent_questions(thread)
                if last:
                    previous_answer = (last.short_answer + " " + last.explanation).strip()[:650]
        profile, _ = LearnerProfile.objects.get_or_create(user=request.user)

        result = self.service_class().answer(
            AnswerRequest(
                question=text,
                user_id=request.user.id,
                experience_level=profile.experience_level,
                previous_questions=previous_questions,
                previous_answer=previous_answer,
            )
        )
        with transaction.atomic():
            question = Question.objects.create(
                user=request.user, text=text, thread=thread, is_follow_up=follow_up,
            )
            answer = Answer.objects.create(
                question=question,
                status=result.status,
                short_answer=result.short_answer,
                explanation=result.explanation,
                law_reference=result.official_clause,
                retrieval_score=result.retrieval_score,
                response_origin=result.origin,
            )
            GuardrailLog.objects.create(
                answer=answer,
                decision=result.guardrail_decision,
                risk_score=result.guardrail_risk_score,
                attempts=result.attempts,
            )
        return Response(AnswerSerializer(answer).data, status=status.HTTP_201_CREATED)

    def get(self, request):
        threads = Question.objects.filter(user=request.user, thread__isnull=True).annotate(
            last_activity=Coalesce(Max("replies__created_at"), "created_at"),
        ).order_by("-last_activity", "-pk")
        return Response(QuestionHistorySerializer(_with_answers(threads)[:50], many=True).data)


class QuestionThreadAPIView(APIView):
    def get(self, request, thread_id):
        root = Question.objects.filter(pk=thread_id, user=request.user, thread__isnull=True).first()
        if root is None:
            raise NotFound("Диалог не найден.")
        replies = root.replies.filter(user=request.user)
        messages = Question.objects.filter(user=request.user, pk__in=[root.pk]) | replies
        return Response(QuestionHistorySerializer(_with_answers(messages.order_by("pk")), many=True).data)


def _with_answers(questions):
    return questions.select_related("answer", "answer__law_reference").defer(
        "answer__law_reference__embedding"
    ).prefetch_related(Prefetch(
        "answer__guardrail_logs", queryset=GuardrailLog.objects.order_by("-created_at"),
        to_attr="ordered_guardrail_logs",
    ))


def _recent_questions(root):
    replies = (
        root.replies.filter(user_id=root.user_id)
        .exclude(answer__status=Answer.Status.INFO)
        .order_by("-pk")
    )
    topic = replies.filter(is_follow_up=False).first() or root
    recent = replies.filter(pk__gt=topic.pk).values_list("text", flat=True)[:2]
    return (topic.text, *reversed(list(recent)))

