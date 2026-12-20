from django.conf import settings
from django.urls import path, re_path
from django.views.static import serve

from . import views

urlpatterns = [
    path("", views.home, name="landing"),
    path("home/", views.home, name="home"),
    path("contact/", views.contact, name="contact"),
    path("project_detail/<str:slug>/", views.project_detail, name="project_detail"),
    path("download-resume/", views.download_latest_resume, name="download_resume"),
    path("robots.txt", views.robots_txt, name="robots_txt"),
]

# Uploaded files (project images, skill logos, resume). Turn off with DJANGO_SERVE_MEDIA=false
# when a web server such as nginx serves MEDIA_ROOT instead.
if settings.DEBUG or settings.SERVE_MEDIA:
    media_prefix = settings.MEDIA_URL.lstrip("/")
    urlpatterns += [
        re_path(rf"^{media_prefix}(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]
