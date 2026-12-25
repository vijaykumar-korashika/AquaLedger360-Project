from django.utils import timezone
from rest_framework import serializers
from .models import ShrimpGrade, DailyRate


class ShrimpGradeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShrimpGrade
        fields = ["id", "count_per_kg", "label","reorder_level_kg", "is_active"]
        read_only_fields = ["id"]


class DailyRateSerializer(serializers.ModelSerializer):
    grade_count = serializers.IntegerField(source="grade.count_per_kg", read_only=True)

    class Meta:
        model = DailyRate
        fields = ["id", "grade", "grade_count", "rate_type", "effective_date",
                  "rate_per_kg", "set_by", "created_at"]
        read_only_fields = ["id", "set_by", "created_at"]

    def validate_effective_date(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError("Rate date cannot be in the past.")
        return value

    def validate_grade(self, grade):
        if not grade.is_active:
            raise serializers.ValidationError("This grade is inactive.")
        return grade

    def validate(self, attrs):
        if self.instance:
            if self.instance.effective_date < timezone.localdate():
                raise serializers.ValidationError("Past rates are locked and cannot be changed.")
            for field in ("grade", "rate_type"):
                if field in attrs and attrs[field] != getattr(self.instance, field):
                    raise serializers.ValidationError(f"{field} cannot be changed.")
        return attrs