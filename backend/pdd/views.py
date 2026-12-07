from django.contrib.auth import authenticate
from django.conf import settings
from django.db import transaction
from django.db.models import Max, Sum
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
)
from .services.answer_service import AnswerRequest, GroundedAnswerService


class HealthAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"status": "ok"})


class PublicStatsAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        references = LawReference.objects.filter(is_active=True)
        cache = AnswerCache.objects.all()
        return Response(
            {
                "clauses": references.count(),
                "embedded_clauses": references.filter(embedding__isnull=False).count(),
                "cache_entries": cache.count(),
                "cache_hits": cache.aggregate(value=Sum("hit_count"))["value"] or 0,
                "source": "ИПС Әділет",
                "source_url": "https://old.adilet.zan.kz/rus/docs/V2300033003",
                "last_updated": references.aggregate(value=Max("last_updated"))["value"],
                "guardrail_mode": "official-source-only",
                "retrieval_mode": "hybrid-pgvector",
                "pipeline_version": settings.PDD_PIPELINE_VERSION,
            }
        )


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
        profile, _ = LearnerProfile.objects.get_or_create(user=request.user)

        result = self.service_class().answer(
            AnswerRequest(
                question=text,
                user_id=request.user.id,
                experience_level=profile.experience_level,
            )
        )
        with transaction.atomic():
            question = Question.objects.create(user=request.user, text=text)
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
        questions = Question.objects.filter(user=request.user).select_related(
            "answer", "answer__law_reference"
        )[:50]
        return Response(QuestionHistorySerializer(questions, many=True).data)

