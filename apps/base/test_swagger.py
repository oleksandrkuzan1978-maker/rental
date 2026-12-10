"""Check Swagger contracts without accessing the database."""

from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIRequestFactory


@override_settings(ALLOWED_HOSTS=["testserver"], CACHES={
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
})
class SwaggerContractTests(SimpleTestCase):
    """Keep documentation usable for authentication, uploads, and lists."""

    def setUp(self):
        """Generate the real public API schema."""
        from config.urls import schema_view
        response = schema_view.without_ui(cache_timeout=0)(
            APIRequestFactory().get("/swagger/", HTTP_ACCEPT="application/json")
        )
        self.assertEqual(response.status_code, 200)
        self.schema = response.data
        self.paths = self.schema["paths"]

    def test_booking_filters_and_pagination(self):
        """Expose inherited filters and the actual paginated response."""
        for path in ("/bookings/mine/", "/bookings/incoming/", "/bookings/mine/deleted/"):
            operation = self.paths[path]["get"]
            names = {p["name"] for p in operation["parameters"]}
            self.assertTrue({"status", "listing", "search", "ordering", "page", "page_size"} <= names)
            schema = operation["responses"]["200"]["schema"]
            self.assertEqual(schema["type"], "object")
            self.assertTrue({"results", "page", "page_size", "total_pages"} <= set(schema["properties"]))

    def test_upload_and_restoration(self):
        """Offer a file chooser and avoid request bodies for restoration."""
        upload = self.paths["/listings/{listing_id}/files/"]["post"]
        self.assertIn("multipart/form-data", upload["consumes"])
        file = next(p for p in upload["parameters"] if p["name"] == "file")
        self.assertEqual((file["in"], file["type"]), ("formData", "file"))
        for path in ("/listings/files/{id}/restore/", "/reviews/{id}/restore/"):
            operation = self.paths[path]["post"]
            self.assertFalse(operation.get("parameters"))
            self.assertIn("200", operation["responses"])
            self.assertNotIn("201", operation["responses"])

    def test_authentication(self):
        """Describe token responses, password input, and logout statuses."""
        for path in ("/auth/login/", "/auth/token/refresh/"):
            responses = self.paths[path]["post"]["responses"]
            self.assertIn("200", responses)
            self.assertNotIn("201", responses)
            self.assertEqual(responses["200"]["schema"]["$ref"], "#/definitions/TokenPairResponse")
        password = self.paths["/auth/password/change/"]["patch"]
        self.assertTrue(any(p["in"] == "body" for p in password["parameters"]))
        self.assertIn("200", self.paths["/auth/logout/"]["post"]["responses"])
        self.assertIn("204", self.paths["/auth/logout-all/"]["post"]["responses"])
