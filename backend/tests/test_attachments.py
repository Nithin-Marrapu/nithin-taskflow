"""
Attachments: upload, list, preview/download and delete files on projects and tasks,
with type and size checks and the same permissions as the project or task.
"""

import pytest

from app.core.config import get_settings
from tests.conftest import login

# The smallest real files of each kind (just their "magic" first bytes plus a little data).
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PDF = b"%PDF-1.4\n%fake pdf body\n"
EXE = b"MZ\x90\x00" + b"\x00" * 64  # a Windows program


def upload(client, headers, url: str, name: str, data: bytes, content_type: str = "application/octet-stream"):
    """POST one file as multipart form data."""
    return client.post(url, files={"file": (name, data, content_type)}, headers=headers)


def task_url(task) -> str:
    return f"/api/tasks/{task['id']}/attachments"


# ---------------------------------- upload ------------------------------------
def test_upload_to_task_and_list(client, admin, admin_headers, project, make_task, upload_folder):
    task = make_task(project["id"])

    response = upload(client, admin_headers, task_url(task), "screen.png", PNG, "image/png")

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["original_name"] == "screen.png"
    assert body["content_type"] == "image/png"
    assert body["size_bytes"] == len(PNG)
    assert body["is_previewable"] is True
    assert body["uploaded_by"]["id"] == admin.id
    assert body["download_url"] == f"/api/attachments/{body['id']}/download"
    # Stored on disk under a random name, not the user's file name.
    stored = [p for p in upload_folder.rglob("*") if p.is_file()]
    assert len(stored) == 1 and stored[0].name != "screen.png"
    listed = client.get(task_url(task), headers=admin_headers).json()
    assert [a["original_name"] for a in listed] == ["screen.png"]


def test_upload_to_project(client, admin_headers, project):
    response = upload(client, admin_headers, f"/api/projects/{project['id']}/attachments", "plan.pdf", PDF)

    assert response.status_code == 201
    assert response.json()["content_type"] == "application/pdf"
    listed = client.get(f"/api/projects/{project['id']}/attachments", headers=admin_headers).json()
    assert len(listed) == 1


def test_upload_is_logged_in_task_history_and_activity(client, admin_headers, project, make_task):
    task = make_task(project["id"])
    upload(client, admin_headers, task_url(task), "photo.jpg", JPEG)

    history = client.get(f"/api/tasks/{task['id']}/activity", headers=admin_headers).json()
    audit = client.get("/api/audit", headers=admin_headers).json()["items"]

    assert any("photo.jpg" in line["message"] for line in history)
    assert any(e["action"] == "attachment.uploaded" for e in audit)


# ---------------------------------- validation --------------------------------
@pytest.mark.parametrize(
    "name, data, reason",
    [
        ("virus.exe", EXE, "isn't allowed"),
        ("virus.png", EXE, "isn't allowed"),  # renamed program: caught by its bytes
        ("photo.pdf", PNG, "ends in '.pdf'"),  # name and content disagree
        ("empty.png", b"", "empty"),
    ],
)
def test_bad_files_are_rejected(client, admin_headers, project, make_task, upload_folder, name, data, reason):
    task = make_task(project["id"])

    response = upload(client, admin_headers, task_url(task), name, data)

    assert response.status_code == 422
    assert reason in response.json()["detail"]
    assert not any(p.is_file() for p in upload_folder.rglob("*"))  # nothing was stored


def test_file_over_the_size_limit_is_rejected(client, admin_headers, project, make_task, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    task = make_task(project["id"])
    too_big = PNG + b"\x00" * (1024 * 1024)

    response = upload(client, admin_headers, task_url(task), "big.png", too_big)

    assert response.status_code == 422
    assert "1 MB" in response.json()["detail"]


def test_folder_names_are_stripped_from_file_names(client, admin_headers, project, make_task):
    task = make_task(project["id"])
    response = upload(client, admin_headers, task_url(task), "../../etc/passwd.png", PNG)
    assert response.json()["original_name"] == "passwd.png"


# --------------------------------- download -----------------------------------
def test_download_and_inline_preview(client, admin_headers, project, make_task):
    task = make_task(project["id"])
    item = upload(client, admin_headers, task_url(task), "screen.png", PNG).json()

    download = client.get(item["download_url"], headers=admin_headers)
    preview = client.get(item["download_url"], params={"inline": "true"}, headers=admin_headers)

    assert download.status_code == 200
    assert download.content == PNG
    assert download.headers["content-type"] == "image/png"
    assert download.headers["content-disposition"].startswith("attachment")
    assert download.headers["x-content-type-options"] == "nosniff"
    assert preview.headers["content-disposition"].startswith("inline")


def test_missing_attachment_is_404(client, admin_headers):
    assert client.get("/api/attachments/999/download", headers=admin_headers).status_code == 404


# -------------------------------- permissions ---------------------------------
def test_employee_can_upload_and_view_on_own_task(client, project, make_task, employee, employee_headers):
    task = make_task(project["id"], assignee_id=employee.id)

    item = upload(client, employee_headers, task_url(task), "proof.jpg", JPEG)

    assert item.status_code == 201
    assert client.get(item.json()["download_url"], headers=employee_headers).status_code == 200


def test_employee_cannot_see_or_upload_on_other_tasks(
    client, admin_headers, project, make_task, other_employee, employee_headers
):
    task = make_task(project["id"], assignee_id=other_employee.id)
    item = upload(client, admin_headers, task_url(task), "secret.pdf", PDF).json()

    assert client.get(task_url(task), headers=employee_headers).status_code == 404
    assert client.get(item["download_url"], headers=employee_headers).status_code == 404
    assert upload(client, employee_headers, task_url(task), "x.png", PNG).status_code == 404


def test_non_members_cannot_upload_to_projects(client, employee_headers, project):
    # Employees who aren't in the project can't see it, so it looks missing (members can upload).
    response = upload(client, employee_headers, f"/api/projects/{project['id']}/attachments", "a.png", PNG)
    assert response.status_code == 404


def test_download_needs_login(client, admin_headers, project, make_task):
    task = make_task(project["id"])
    item = upload(client, admin_headers, task_url(task), "a.png", PNG).json()
    assert client.get(item["download_url"]).status_code == 401


# ---------------------------------- delete ------------------------------------
def test_uploader_or_admin_can_delete(
    client, admin_headers, project, make_task, employee, employee_headers, upload_folder
):
    task = make_task(project["id"], assignee_id=employee.id)
    mine = upload(client, employee_headers, task_url(task), "mine.png", PNG).json()
    admins = upload(client, admin_headers, task_url(task), "admins.png", PNG).json()

    # The employee can't delete the admin's file, but can delete their own.
    assert client.delete(f"/api/attachments/{admins['id']}", headers=employee_headers).status_code == 403
    assert client.delete(f"/api/attachments/{mine['id']}", headers=employee_headers).status_code == 204
    # The admin can delete anyone's.
    assert client.delete(f"/api/attachments/{admins['id']}", headers=admin_headers).status_code == 204

    assert client.get(task_url(task), headers=admin_headers).json() == []
    assert not any(p.is_file() for p in upload_folder.rglob("*"))  # files are gone from storage too


def test_deleting_a_task_removes_its_files(client, admin_headers, project, make_task, upload_folder):
    task = make_task(project["id"])
    upload(client, admin_headers, task_url(task), "a.png", PNG)

    client.delete(f"/api/tasks/{task['id']}", headers=admin_headers)

    assert not any(p.is_file() for p in upload_folder.rglob("*"))


def test_deleting_a_project_removes_all_its_files(client, admin_headers, project, make_task, upload_folder):
    task = make_task(project["id"])
    upload(client, admin_headers, task_url(task), "a.png", PNG)
    upload(client, admin_headers, f"/api/projects/{project['id']}/attachments", "b.pdf", PDF)

    client.delete(f"/api/projects/{project['id']}", headers=admin_headers)

    assert not any(p.is_file() for p in upload_folder.rglob("*"))


# --------------------------------- archived -----------------------------------
def test_archived_project_files_are_read_only(client, admin_headers, project, make_task):
    task = make_task(project["id"])
    item = upload(client, admin_headers, task_url(task), "a.png", PNG).json()
    client.post(f"/api/projects/{project['id']}/archive", headers=admin_headers)

    assert upload(client, admin_headers, task_url(task), "b.png", PNG).status_code == 409
    assert client.delete(f"/api/attachments/{item['id']}", headers=admin_headers).status_code == 409
    assert client.get(item["download_url"], headers=admin_headers).status_code == 200  # still downloadable


def test_employee_sees_project_files_only_when_they_have_tasks_there(
    client, admin_headers, project, make_task, employee
):
    upload(client, admin_headers, f"/api/projects/{project['id']}/attachments", "spec.pdf", PDF)
    headers = login(client, employee)
    url = f"/api/projects/{project['id']}/attachments"

    assert client.get(url, headers=headers).status_code == 404
    make_task(project["id"], assignee_id=employee.id)
    assert len(client.get(url, headers=headers).json()) == 1
