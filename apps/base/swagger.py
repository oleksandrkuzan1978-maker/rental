"""Keep generated Swagger filters and list responses aligned with the API."""

from drf_yasg import openapi
from drf_yasg.inspectors import DrfAPICompatInspector, SwaggerAutoSchema


class RentalFilterInspector(DrfAPICompatInspector):
    """Infer model filters without evaluating an authenticated queryset."""

    def get_filter_backend_params(self, filter_backend):
        """Supply the serializer model when the view has no static queryset."""
        queryset = self.view.queryset
        if queryset is None:
            serializer = self.view.get_serializer_class()
            model = getattr(getattr(serializer, "Meta", None), "model", None)
            if model is not None:
                queryset = model._default_manager.none()
        filterset = filter_backend.get_filterset_class(self.view, queryset)
        if filterset is None:
            return []
        return [
            openapi.Parameter(name, openapi.IN_QUERY, type=openapi.TYPE_STRING,
                              description=str(field.label or name),
                              required=field.extra.get("required", False))
            for name, field in filterset.base_filters.items()
        ]


class RentalAutoSchema(SwaggerAutoSchema):
    """Apply pagination to explicitly documented list response arrays too."""

    def get_response_schemas(self, response_serializers):
        """Wrap successful array responses in the actual pagination envelope."""
        responses = super().get_response_schemas(response_serializers)
        if self.should_page():
            for code, response in responses.items():
                schema = response.get("schema")
                if str(code).startswith("2") and schema and schema.get("type") == "array":
                    response["schema"] = self.get_paginated_response(schema) or schema
        return responses
