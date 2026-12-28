"""Shared serializers for the IWACU domain APIs.

The factory is intentionally used for simple CRUD resources. Business-critical
operations (checkout, stock movement, journal posting, refunds, delivery state
changes) use dedicated serializers/views and service functions instead.
"""
from rest_framework import serializers


class ValidatedModelSerializer(serializers.ModelSerializer):
    """Run model.full_clean() before persistence and scope FK choices by tenant."""

    related_scope = {}

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        membership = getattr(request, "supermarket_membership", None) if request else None
        if membership is not None:
            for field_name, lookup in self.related_scope.items():
                field = fields.get(field_name)
                if field is not None and getattr(field, "queryset", None) is not None:
                    field.queryset = field.queryset.filter(**{lookup: membership.supermarket})
        return fields

    def create(self, validated_data):
        model = self.Meta.model
        m2m_data = {}
        for field in model._meta.many_to_many:
            if field.name in validated_data:
                m2m_data[field.name] = validated_data.pop(field.name)
        instance = model(**validated_data)
        instance.full_clean()
        instance.save()
        for name, value in m2m_data.items():
            getattr(instance, name).set(value)
        return instance

    def update(self, instance, validated_data):
        m2m_data = {}
        for field in instance._meta.many_to_many:
            if field.name in validated_data:
                m2m_data[field.name] = validated_data.pop(field.name)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.full_clean()
        instance.save()
        for name, value in m2m_data.items():
            getattr(instance, name).set(value)
        return instance


def make_model_serializer(model, *, read_only=(), related_scope=None, exclude=(), name=None):
    """Build a ModelSerializer with explicit read-only fields and scoped FKs."""
    meta_attrs = {"model": model}
    if exclude:
        meta_attrs["exclude"] = tuple(exclude)
    else:
        meta_attrs["fields"] = "__all__"
    if read_only:
        meta_attrs["read_only_fields"] = tuple(read_only)
    meta = type("Meta", (), meta_attrs)
    serializer_name = name or f"{model.__name__}ApiSerializer"
    return type(
        serializer_name,
        (ValidatedModelSerializer,),
        {"Meta": meta, "related_scope": dict(related_scope or {})},
    )
