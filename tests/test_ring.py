"""Ring is a module of its own: one role, one play, one switch, one login."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _load(path):
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


def test_the_ring_play_runs_the_ring_role_only_and_is_off_by_default():
    plays = [play for play in _load("playbooks/site.yml") if "ring" in play.get("tags", [])]
    assert len(plays) == 1
    assert plays[0]["tags"] == ["ring"]
    assert plays[0]["vars"] == {"ring_enabled": False}
    (converge,) = plays[0]["tasks"]
    assert converge["when"] == "ring_enabled | bool"
    assert [task["ansible.builtin.include_role"]["name"] for task in converge["block"]] == ["ring"]


def test_ring_mqtt_and_the_streams_use_the_login_the_broker_knows():
    variables = {
        task["ansible.builtin.include_role"]["name"].rsplit(".", 1)[1]: task["vars"]
        for task in _load("roles/ring/tasks/main.yml") if "ansible.builtin.include_role" in task
    }
    (user,) = variables["mosquitto"]["mosquitto_users"]
    ring = variables["ring_mqtt"]
    login = (user["name"], user["password"])
    assert (ring["ring_mqtt_mqtt_user"], ring["ring_mqtt_mqtt_password"]) == login
    assert (ring["ring_mqtt_livestream_user"], ring["ring_mqtt_livestream_pass"]) == login
