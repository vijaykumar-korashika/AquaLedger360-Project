from rest_framework import serializers


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)