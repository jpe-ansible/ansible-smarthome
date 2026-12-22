"""The homeassistant role hands the collection role a check URL and its companion
flags.

The check URL is the https URL the staged settings must survive (200 through
the reverse proxy before promotion). It is composed from the published
tofu_data.ingress row for this app exactly the way roles/traefik composes
each router rule: the row's explicit fqdn when published, else
<hostname|name>.<ingress_domain>. Never from tofu_data.domain, the apex zone
(docs/IP_AUTHORITY.md and tests/test_fronted_urls_use_ingress_domain.py):
an apex-built fronted name resolves to the bare guest or NXDOMAIN, so the
promotion gate would verify the wrong endpoint. An estate that does not
front Home Assistant yields an empty URL, which skips the check.

The role also offers the collection's companion services, each behind a
homeassistant_companion_<name>_enabled flag that deploys the collection role
of the same name. Only the Wyoming flag defaults to true, and each flag must
gate only its own include_role.
"""

from pathlib import Path

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles/homeassistant"
DEFAULTS = yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))
MAIN_TASKS = yaml.safe_load((ROLE / "tasks/main.yml").read_text(encoding="utf-8"))
INGRESS_DOMAIN = "ingress.example.test"
APEX_DOMAIN = "apex.example.test"


def _render(value, variables):
    templar = Templar(loader=DataLoader(), variables=variables)
    return templar.template(trust_as_template(value))


def _check_url(tofu_data):
    variables = {"tofu_data": tofu_data, "ingress_domain": INGRESS_DOMAIN}
    variables["homeassistant_ingress_route"] = _render(
        DEFAULTS["homeassistant_ingress_route"], variables
    )
    return _render(DEFAULTS["homeassistant_http_check_url"], variables)


def test_check_url_is_empty_when_the_estate_does_not_front_home_assistant():
    # The apex must never leak in: tofu_data.domain exists but is not the
    # zone a fronted URL is built from.
    for tofu_data in (
        {},
        {"domain": APEX_DOMAIN},
        {"domain": APEX_DOMAIN, "ingress": [{"name": "seerr", "ip": "192.0.2.10"}]},
    ):
        assert _check_url(tofu_data) == "", tofu_data


def test_check_url_is_composed_from_the_ingress_row_like_the_traefik_builder():
    plain = {"name": "homeassistant", "ip": "192.0.2.15", "port": 8123}
    cases = (
        (plain, f"https://homeassistant.{INGRESS_DOMAIN}"),
        ({"name": "homeassistant", "fqdn": "ha-front.example.test"}, "https://ha-front.example.test"),
        # Selected by the tofu table key, not by hostname: a row named
        # something else never fronts this app.
        ({"name": "other", "hostname": "homeassistant"}, ""),
        (
            {**plain, "hostname": "ha"},
            f"https://ha.{INGRESS_DOMAIN}",
        ),
        (
            {**plain, "fqdn": "ha-front.example.test", "hostname": "ha"},
            "https://ha-front.example.test",
        ),
    )
    for row, expected in cases:
        tofu_data = {"domain": APEX_DOMAIN, "ingress": [{"name": "seerr"}, row]}
        assert _check_url(tofu_data) == expected, row


def test_explicit_fqdn_does_not_require_ingress_domain():
    variables = {
        "tofu_data": {
            "ingress": [
                {"name": "homeassistant", "fqdn": "ha-front.example.test"}
            ]
        }
    }
    variables["homeassistant_ingress_route"] = _render(
        DEFAULTS["homeassistant_ingress_route"], variables
    )
    assert _render(DEFAULTS["homeassistant_http_check_url"], variables) == (
        "https://ha-front.example.test"
    )


def test_deploy_reads_the_token_before_the_collection_role_and_hands_it_both_inputs():
    import_index = next(
        index for index, task in enumerate(MAIN_TASKS)
        if task.get("ansible.builtin.import_tasks") == "api_token.yml"
    )
    deploy_index = next(
        index for index, task in enumerate(MAIN_TASKS)
        if task.get("ansible.builtin.include_role", {}).get("name") == "jacobpevans.home_assistant.home_assistant"
    )
    assert import_index < deploy_index
    deploy = MAIN_TASKS[deploy_index]
    assert deploy["no_log"] is True
    # Its value while a restore is pending is covered in test_homeassistant_restore.py.
    assert "homeassistant_api_token | default('', true)" in deploy["vars"]["home_assistant_api_token"]
    assert deploy["vars"]["home_assistant_http_check_url"] == "{{ homeassistant_http_check_url }}"


def test_the_configuration_package_path_is_gone_everywhere():
    assert not (ROLE / "tasks/config_packages.yml").exists()
    assert "config_packages" not in (ROLE / "tasks/main.yml").read_text(encoding="utf-8")


def test_proxy_defaults_are_unchanged():
    assert DEFAULTS["homeassistant_http_proxy_enabled"] is True
    assert DEFAULTS["homeassistant_trusted_proxies"] == (
        "{{ tofu_data['ingress_hosts'] | default([]) }}"
    )
    deploy = next(
        task for task in MAIN_TASKS
        if task.get("ansible.builtin.include_role", {}).get("name") == "jacobpevans.home_assistant.home_assistant"
    )
    assert deploy["vars"]["home_assistant_trusted_proxies"] == (
        "{{ homeassistant_trusted_proxies if homeassistant_http_proxy_enabled else [] }}"
    )


COMPANION_BASE_VARS = {
    "matter_server": "matter_server_base_dir",
    "esphome": "esphome_base_dir",
    "wyoming": "wyoming_base_dir",
    "airconnect": "airconnect_base_dir",
    "music_assistant": "music_assistant_base_dir",
}


def test_only_the_wyoming_companion_is_on_by_default():
    assert {
        key: value for key, value in DEFAULTS.items()
        if key.startswith("homeassistant_companion_")
    } == {
        f"homeassistant_companion_{name}_enabled": name == "wyoming"
        for name in COMPANION_BASE_VARS
    }


def test_each_companion_flag_gates_its_own_collection_role():
    deploy_index = next(
        index for index, task in enumerate(MAIN_TASKS)
        if task.get("ansible.builtin.include_role", {}).get("name")
        == "jacobpevans.home_assistant.home_assistant"
    )
    for name, base_var in COMPANION_BASE_VARS.items():
        include = next(
            task for task in MAIN_TASKS
            if task.get("ansible.builtin.include_role", {}).get("name")
            == f"jacobpevans.home_assistant.{name}"
        )
        assert include["when"] == f"homeassistant_companion_{name}_enabled | bool"
        expected = {base_var: "{{ homeassistant_data_dir }}/" + name}
        if name == "wyoming":
            expected["wyoming_whisper_model"] = "{{ homeassistant_wyoming_whisper_model }}"
        assert include["vars"] == expected
    # Every companion include comes after the Home Assistant deploy, and no
    # companion is included twice.
    include_indexes = [
        index for index, task in enumerate(MAIN_TASKS)
        if "ansible.builtin.include_role" in task
        and task["ansible.builtin.include_role"]["name"]
        != "jacobpevans.home_assistant.home_assistant"
    ]
    assert all(index > deploy_index for index in include_indexes)
    assert len(include_indexes) == len(COMPANION_BASE_VARS)


def test_companions_requiring_a_secret_are_not_included():
    # mosquitto (mosquitto_users) and ring_mqtt (ring_mqtt_mqtt_password)
    # require credentials this role cannot supply a sensible default for, so
    # they are deliberately absent until an operator wires their secrets.
    included = {
        task["ansible.builtin.include_role"]["name"]
        for task in MAIN_TASKS if "ansible.builtin.include_role" in task
    }
    for name in ("jacobpevans.home_assistant.mosquitto",
                 "jacobpevans.home_assistant.ring_mqtt"):
        assert name not in included
