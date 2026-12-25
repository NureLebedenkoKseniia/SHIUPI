"""ЛР3: власний сценарій Лебеденко К. А. Додано після матриці, до T1 (d3f33dd) не входить."""


# AC-03-01, NFR-L06: пошта з апострофом зберігається точно й під час редагування заявки
def test_patch_email_with_apostrophe_round_trip(client, make_app):
    app = make_app()
    before = client.get(f"/applications/{app['id']}").json()
    email = "o'brien@example.com"

    resp = client.patch(f"/applications/{app['id']}", json={"applicant_email": email})
    assert resp.status_code == 200
    assert resp.json()["applicant_email"] == email

    after = client.get(f"/applications/{app['id']}").json()
    assert after["applicant_email"] == email
    changed = {key for key in after if after[key] != before[key]}
    assert changed <= {"applicant_email", "updated_at"}
