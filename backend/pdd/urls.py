from django.urls import path

from .views import (
    AnswerFeedbackAPIView,
    HealthAPIView,
    LoginAPIView,
    MaterialsAPIView,
    ProfileAPIView,
    PublicStatsAPIView,
    QuestionAPIView,
    QuestionThreadAPIView,
    RegisterAPIView,
    RoadSignsAPIView,
)


urlpatterns = [
    path("health/", HealthAPIView.as_view(), name="health"),
    path("public/stats/", PublicStatsAPIView.as_view(), name="public-stats"),
    path("public/materials/", MaterialsAPIView.as_view(), name="materials"),
    path("public/signs/", RoadSignsAPIView.as_view(), name="road-signs"),
    path("auth/register/", RegisterAPIView.as_view(), name="register"),
    path("auth/login/", LoginAPIView.as_view(), name="login"),
    path("profile/", ProfileAPIView.as_view(), name="profile"),
    path("questions/", QuestionAPIView.as_view(), name="questions"),
    path("questions/<int:thread_id>/", QuestionThreadAPIView.as_view(), name="question-thread"),
    path("feedback/", AnswerFeedbackAPIView.as_view(), name="feedback"),
]

