import uuid

from django.utils import timezone
from rest_framework import serializers

from .models import ServiceRequests


class ServiceRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceRequests
        fields = [
            "ticket_number",
            "category",
            "description",
            "priority",
            "status",
            "created_at",
            "updated_at",
        ]


class ServiceRequestCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating a service request."""

    category = serializers.CharField(max_length=40, trim_whitespace=True, allow_blank=False)
    description = serializers.CharField(max_length=2000, trim_whitespace=True, allow_blank=False)
    priority = serializers.CharField(max_length=10, trim_whitespace=True, allow_blank=False)

    class Meta:
        model = ServiceRequests
        fields = [
            "category",
            "description",
            "priority",
        ]

    def create(self, validated_data):
        now = timezone.now()
        return ServiceRequests.objects.create(
            request_id=uuid.uuid4(),
            ticket_number=f"SRV-{uuid.uuid4().hex[:12].upper()}",
            status="OPEN",
            created_at=now,
            updated_at=now,
            **validated_data,
        )

    def validate(self, attrs):
        unknown = sorted(set(self.initial_data) - set(self.fields))
        if unknown:
            raise serializers.ValidationError({name: "Unsupported field." for name in unknown})
        return attrs
