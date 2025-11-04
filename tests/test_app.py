from app import create_app


def test_application_factory_loads():
    app = create_app()
    assert app is not None
    assert app.testing is False


def test_public_and_api_endpoints():
    app = create_app()
    client = app.test_client()

    resp_meta = client.get('/api/meta')
    assert resp_meta.status_code == 200
    data = resp_meta.get_json()
    assert isinstance(data, dict)

    resp_root = client.get('/')
    assert resp_root.status_code == 200
    assert b'<html' in resp_root.data.lower()
