from django.contrib import admin

from .models import (
    Answer,
    AnswerCache,
    AnswerFeedback,
    GuardrailLog,
    LawReference,
    LearnerProfile,
    Question,
)


@admin.register(LawReference)
class LawReferenceAdmin(admin.ModelAdmin):
    list_display = (
        "article_number",
        "paragraph",
        "title",
        "language",
        "last_updated",
        "is_active",
        "has_embedding",
    )
    search_fields = ("article_number", "title", "text")
    list_filter = ("language", "last_updated", "is_active", "embedding_model")

    @admin.display(boolean=True, description="Vector")
    def has_embedding(self, obj):
        return obj.embedding is not None


@admin.register(AnswerCache)
class AnswerCacheAdmin(admin.ModelAdmin):
    list_display = (
        "normalized_question",
        "status",
        "law_reference",
        "hit_count",
        "generation_model",
        "expires_at",
    )
    search_fields = ("normalized_question", "short_answer")
    list_filter = ("status", "language", "experience_level", "pipeline_version")
    readonly_fields = ("question_hash", "hit_count", "last_hit_at", "created_at", "updated_at")


admin.site.register(LearnerProfile)
admin.site.register(Question)
admin.site.register(Answer)
admin.site.register(GuardrailLog)
admin.site.register(AnswerFeedback)

