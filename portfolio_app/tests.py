import shutil
import tempfile

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Inbox, Project, Resume

TEST_MEDIA = tempfile.mkdtemp()


@override_settings(
    MEDIA_ROOT=TEST_MEDIA,
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)
class PortfolioViewTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.project = Project.objects.create(
            title="Sample Project",
            slug="sample-project",
            short_description="A short description of the sample project.",
            feature="First\nSecond",
        )

    def test_home_lists_projects(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sample Project")

    def test_project_detail_has_own_title_and_preview_tags(self):
        response = self.client.get(reverse("project_detail", args=["sample-project"]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<title>Sample Project | Yosef Emyayu</title>", html=False)
        self.assertContains(response, 'property="og:title" content="Sample Project | Yosef Emyayu"')

    def test_unknown_project_is_404(self):
        response = self.client.get(reverse("project_detail", args=["no-such-project"]))
        self.assertEqual(response.status_code, 404)

    def test_feature_is_formatted_once(self):
        self.project.refresh_from_db()
        self.assertEqual(self.project.feature, "<li>First</li><li>Second</li>")

    def test_contact_saves_message(self):
        response = self.client.post(
            reverse("contact"), {"email": "visitor@example.com", "message": "Hello"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Inbox.objects.count(), 1)
        self.assertEqual(response["HX-Trigger"], "success")

    def test_contact_rejects_bad_email(self):
        response = self.client.post(reverse("contact"), {"email": "nope", "message": "Hello"})
        self.assertContains(response, "Invalid email format.")
        self.assertEqual(Inbox.objects.count(), 0)

    @override_settings(CONTACT_RATE_LIMIT=2)
    def test_contact_is_rate_limited(self):
        for i in range(2):
            self.client.post(
                reverse("contact"), {"email": "visitor@example.com", "message": f"Message {i}"}
            )
        response = self.client.post(
            reverse("contact"), {"email": "visitor@example.com", "message": "One too many"}
        )
        self.assertContains(response, "Please try again later.")
        self.assertEqual(Inbox.objects.count(), 2)

    def test_resume_404_when_none(self):
        response = self.client.get(reverse("download_resume"))
        self.assertEqual(response.status_code, 404)

    def test_resume_download_works_with_several_resumes(self):
        for note in ("old", "new"):
            Resume.objects.create(
                note=note,
                resume=SimpleUploadedFile(f"{note}.pdf", b"%PDF-1.4 test", "application/pdf"),
            )
        response = self.client.get(reverse("download_resume"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("resume_new", response["Content-Disposition"])

    def test_robots_txt(self):
        response = self.client.get("/robots.txt")
        self.assertContains(response, "Disallow: /admin/")
