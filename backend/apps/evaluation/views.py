from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.permissions import IsAdminUser

from .models import EvaluationRun
from .serializers import EvaluationRunSerializer, EvaluationRunSummarySerializer


@extend_schema(responses={200: EvaluationRunSummarySerializer(many=True)})
class EvaluationRunListView(generics.ListAPIView):
    """Stored evaluation runs. Staff only: these are global quality artifacts."""

    queryset = EvaluationRun.objects.all().order_by("-created_at")
    serializer_class = EvaluationRunSummarySerializer
    permission_classes = [IsAdminUser]


@extend_schema(responses={200: EvaluationRunSerializer})
class EvaluationRunDetailView(generics.RetrieveAPIView):
    queryset = EvaluationRun.objects.all()
    serializer_class = EvaluationRunSerializer
    permission_classes = [IsAdminUser]
    lookup_field = "pk"

    def get_object(self):
        run = EvaluationRun.objects.filter(pk=self.kwargs["pk"]).first()
        if run is None:
            raise Http404
        return run
