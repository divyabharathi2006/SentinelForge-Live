from fastapi.testclient import TestClient

from app import auth, main, store


def test_admin_visual_effects_setting_requires_auth_and_persists(tmp_path, monkeypatch):
    monkeypatch.setenv('SENTINEL_DB', str(tmp_path / 'test.sqlite3'))
    monkeypatch.setenv('ADMIN_INITIAL_PASSWORD', 'StrongAdminPass123!')
    store.init()
    auth.bootstrap_admin()

    with TestClient(main.app) as client:
        # Unauthenticated request is rejected
        unauth = client.post('/admin/visual-effects', json={'beach_sand_enabled': False})
        assert unauth.status_code == 401

        # Default health values
        health = client.get('/health').json()
        assert health['beach_sand_enabled'] is True
        assert health['visual_effects'] == {
            'beach_sand_enabled': True,
            'vessels_enabled': True,
            'day_night_mode': 'auto',
            'rain_mode': 'sometimes',
            'clouds_birds_enabled': True,
        }

        # Sign in as admin and toggle individual addons
        login = client.post('/auth/login', json={'username': 'admindivya', 'password': 'StrongAdminPass123!'})
        assert login.status_code == 200
        off = client.post('/admin/visual-effects', json={
            'beach_sand_enabled': False,
            'vessels_enabled': False,
            'day_night_mode': 'night',
            'rain_mode': 'on',
            'clouds_birds_enabled': False,
        })
        assert off.status_code == 200
        assert off.json() == {
            'beach_sand_enabled': False,
            'vessels_enabled': False,
            'day_night_mode': 'night',
            'rain_mode': 'on',
            'clouds_birds_enabled': False,
        }
        assert client.get('/health').json()['beach_sand_enabled'] is False
        assert client.get('/admin/overview').json()['visual_effects']['day_night_mode'] == 'night'

        # Validation rejects invalid enum values
        bad = client.post('/admin/visual-effects', json={'day_night_mode': 'eclipse'})
        assert bad.status_code == 400
        bad_rain = client.post('/admin/visual-effects', json={'rain_mode': 'hail'})
        assert bad_rain.status_code == 400

        # Restore defaults
        on = client.post('/admin/visual-effects', json={
            'beach_sand_enabled': True,
            'vessels_enabled': True,
            'day_night_mode': 'auto',
            'rain_mode': 'sometimes',
            'clouds_birds_enabled': True,
        })
        assert on.status_code == 200
        assert client.get('/health').json()['beach_sand_enabled'] is True
