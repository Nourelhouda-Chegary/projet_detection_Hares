"""Tests for camera/zone CRUD, RBAC roles, normalized coords, and credential masking."""

from fastapi.testclient import TestClient


def test_camera_rbac_and_credential_masking(
    app: TestClient, admin_token: str, supervisor_token: str
) -> None:
    payload = {
        "name": "cam_gate_1",
        "source": "rtsp://operator:mysecret@10.0.0.12:554/h264",
        "location": "North Gate",
    }
    sup_resp = app.post(
        "/cameras", json=payload, headers={"Authorization": f"Bearer {supervisor_token}"}
    )
    assert sup_resp.status_code == 403

    adm_resp = app.post(
        "/cameras", json=payload, headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert adm_resp.status_code == 201
    data = adm_resp.json()
    assert data["source"] == "rtsp://***:***@10.0.0.12:554/h264"
    assert "mysecret" not in data["source"]

    list_resp = app.get("/cameras", headers={"Authorization": f"Bearer {supervisor_token}"})
    assert list_resp.status_code == 200
    assert list_resp.json()[0]["source"] == "rtsp://***:***@10.0.0.12:554/h264"


def test_zone_normalized_coordinates_and_rbac(
    app: TestClient, admin_token: str, supervisor_token: str
) -> None:
    cam = app.post(
        "/cameras",
        json={"name": "cam_crane", "source": "/videos/crane.mp4", "location": "Crane"},
        headers={"Authorization": f"Bearer {admin_token}"},
    ).json()

    # Rejects pixel coordinates > 1.0
    bad_zone = app.post(
        "/zones",
        json={
            "camera_id": cam["id"],
            "name": "bad_px",
            "points": [[100, 100], [400, 100], [400, 400]],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert bad_zone.status_code == 422

    # Accepts normalized [0, 1] coordinates
    ok_zone = app.post(
        "/zones",
        json={
            "camera_id": cam["id"],
            "name": "crane_danger",
            "points": [[0.1, 0.2], [0.5, 0.2], [0.5, 0.8], [0.1, 0.8]],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert ok_zone.status_code == 201
    assert ok_zone.json()["camera_name"] == "cam_crane"

    # Supervisor cannot delete zones
    del_sup = app.delete(
        f"/zones/{ok_zone.json()['id']}",
        headers={"Authorization": f"Bearer {supervisor_token}"},
    )
    assert del_sup.status_code == 403
