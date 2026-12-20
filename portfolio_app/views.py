import logging
import os

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError
from django.db.models import Prefetch
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils.text import slugify

from .models import (
    Certifications,
    Education,
    Experience,
    Inbox,
    Profile,
    Project,
    Resume,
    Skill,
    SocialLink,
    Tag,
)

logger = logging.getLogger(__name__)


def get_common_context():
    """Context shared by every page."""
    return {
        "profile": Profile.objects.first(),
        "skills": Skill.objects.all(),
        "social_links": SocialLink.objects.order_by("-id"),
        "educations": Education.objects.all(),
        "certifications": Certifications.objects.all(),
        "experiences": Experience.objects.order_by("-start_date"),
        "tags": Tag.objects.exclude(skills__isnull=True)
        .distinct()
        .prefetch_related(Prefetch("skills", queryset=Skill.objects.all())),
    }


def _projects():
    return Project.objects.prefetch_related("images", "tags", "skills_used")


def home(request):
    context = {**get_common_context(), "projects": _projects()}
    return render(request, "index.html", context)


def project_detail(request, slug):
    project = get_object_or_404(_projects(), slug=slug)
    context = {**get_common_context(), "project": project}
    return render(request, "pages/project_detail.html", context)


def _client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR", "")


def _rate_limited(request):
    """True when this IP has sent CONTACT_RATE_LIMIT messages in the current window."""
    key = f"contact-rate:{_client_ip(request)}"
    cache.add(key, 0, settings.CONTACT_RATE_WINDOW_SECONDS)
    try:
        count = cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.set(key, 1, settings.CONTACT_RATE_WINDOW_SECONDS)
        count = 1
    return count > settings.CONTACT_RATE_LIMIT


def contact(request):
    context = {
        "error": "",
        "success": "",
        "form_data": {},  # To preserve user input
    }
    success_trigger = ""

    if request.method == "POST":
        email = (request.POST.get("email") or "").strip()
        message = (request.POST.get("message") or "").strip()

        # Preserve input data in case of errors
        context["form_data"] = {"email": email, "message": message}

        if not email or not message:
            context["error"] = "Email and message cannot be empty."
        elif len(message) > 500:
            context["error"] = "Please keep your message under 500 characters."
        elif _rate_limited(request):
            context["error"] = "You have sent several messages already. Please try again later."
        else:
            try:
                validate_email(email)
                inbox = Inbox.objects.create(sender_email=email[:100], message=message)
                success_trigger = "success"
                context["form_data"] = {}
                context["delivery_time"] = inbox.delivered_time
            except ValidationError:
                context["error"] = "Invalid email format."
            except IntegrityError:
                context["error"] = "It looks like you've already sent this message. Thank you!"
            except Exception:
                logger.exception("Contact form message could not be saved")
                context["error"] = "Your message could not be sent. Please try again later."

    response = render(request, "partials/contact-form-content.html", context)
    response["HX-Trigger"] = success_trigger
    return response


CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}


def download_latest_resume(request):
    resume = Resume.objects.order_by("-created_at").first()
    if not resume or not resume.resume or not os.path.exists(resume.resume.path):
        raise Http404("Resume not available")

    name, ext = os.path.splitext(os.path.basename(resume.resume.name))
    response = FileResponse(
        resume.resume.open("rb"),
        as_attachment=True,
        filename=f"resume_{slugify(name)}{ext}",
    )
    response["Content-Type"] = CONTENT_TYPES.get(ext.lower(), "application/octet-stream")
    return response


def robots_txt(request):
    lines = ["User-agent: *", "Disallow: /admin/", "Disallow: /contact/"]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")
