from rest_framework import serializers

from activities.models import EventLog
from contacts.models import Source
from scoring.models import Tier


class LeadInSerializer(serializers.Serializer):
    source = serializers.ChoiceField(choices=Source.values)
    name = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    email = serializers.EmailField(max_length=254)
    phone = serializers.CharField(max_length=50, required=False, allow_blank=True, allow_null=True, default="")
    company = serializers.CharField(max_length=200, required=False, allow_blank=True, allow_null=True, default="")
    message = serializers.CharField(max_length=10000, required=False, allow_blank=True, allow_null=True, default="")
    lead_id = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    request_id = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")


class QualificationInSerializer(serializers.Serializer):
    score = serializers.IntegerField(min_value=0, max_value=100, allow_null=True, required=False, default=None)
    tier = serializers.ChoiceField(choices=Tier.values)
    recommended_action = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    summary = serializers.CharField(required=False, allow_blank=True, default="")
    details = serializers.JSONField(required=False, default=dict)
    model = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    deal_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    request_id = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")

    def validate_details(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Must be a JSON object.")
        return value


class CompanyInSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    domain = serializers.CharField(max_length=253, required=False, allow_blank=True)
    website_title = serializers.CharField(max_length=300, required=False, allow_blank=True)
    website_summary = serializers.CharField(required=False, allow_blank=True)


class TaskInSerializer(serializers.Serializer):
    contact_id = serializers.UUIDField()
    deal_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    title = serializers.CharField(max_length=300)
    due_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    request_id = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")


class EventInSerializer(serializers.ModelSerializer):
    class Meta:
        model = EventLog
        fields = ["request_id", "workflow", "status", "http_status", "message", "n8n_execution_id", "details"]
