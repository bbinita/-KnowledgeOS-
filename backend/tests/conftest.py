import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return User.objects.create_user(
        email="alice@example.com",
        password="S3curePass!23",
        first_name="Alice",
        last_name="Nguyen",
    )


@pytest.fixture
def other_user(db):
    return User.objects.create_user(
        email="bob@example.com",
        password="S3curePass!23",
        first_name="Bob",
    )


@pytest.fixture
def auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def other_client(other_user):
    client = APIClient()
    client.force_authenticate(user=other_user)
    return client


@pytest.fixture
def workspace(user):
    from apps.workspaces.services import create_workspace

    return create_workspace(owner=user, name="ML Research", description="Papers and notes")


@pytest.fixture
def other_workspace(other_user):
    from apps.workspaces.services import create_workspace

    return create_workspace(owner=other_user, name="Private notes")


@pytest.fixture
def pdf_file():
    from django.core.files.uploadedfile import SimpleUploadedFile

    content = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<<>>\n%%EOF\n"
    return SimpleUploadedFile("attention-paper.pdf", content, content_type="application/pdf")


@pytest.fixture
def text_file():
    from django.core.files.uploadedfile import SimpleUploadedFile

    content = b"# Lecture notes\n\nSupervised learning uses labelled examples.\n"
    return SimpleUploadedFile("notes.md", content, content_type="text/markdown")
