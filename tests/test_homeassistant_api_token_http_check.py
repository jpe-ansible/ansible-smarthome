"""The homeassistant role hands the collection role an API token and a check URL, both
resolved here and never hard-coded.

Since jacobpevans.home_assistant 0.4.0 the reverse-proxy settings
(use_x_forwarded_for, trusted_proxies) are applied over Home Assistant's
WebSocket API instead of a rendered <config>/packages/http.yaml. That needs a
long-lived access token, read at converge time from its grammar leaf with
dryvist.homelab.secret_path. The published secrets arrangement supplies the
zone, and the field is HOMEASSISTANT_MAIN_RW_API_TOKEN. The controller-side
read follows roles/grafana_stack/tasks/vmauth_token.yml: failed_when false,
then an assert that accepts ONLY an absent path as a read error. An absent
path or field yields an empty token, which makes the collection skip the http
settings -- never a failure, never a logged value.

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
of the same name. Those flags must all default to false so an untouched
converge renders exactly what it did before the companions existed, and each
one must gate only its own include_role.
"""

from pathlib import Path

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles/homeassistant"
TOKEN_TASKS = yaml.safe_load((ROLE / "tasks/api_token.yml").read_text(encoding="utf-8"))
OPENBAO_TASKS = yaml.safe_load(
    (ROOT / "playbooks/tasks/read_openbao_leaves.yml").read_text(encoding="utf-8")
)
API_TOKEN_INCLUDE = next(
    task for task in TOKEN_TASKS if "ansible.builtin.include_tasks" in task
)
API_TOKEN_INPUTS = API_TOKEN_INCLUDE["vars"]
DEFAULTS = yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))
MAIN_TASKS = yaml.safe_load((ROLE / "tasks/main.yml").read_text(encoding="utf-8"))
INGRESS_DOMAIN = "ingress.example.test"
APEX_DOMAIN = "apex.example.test"
SAMPLE_TOKEN = "fixture-homeassistant-token"


def _task(name):
    return next(
        task
        for task in TOKEN_TASKS + OPENBAO_TASKS
        if task.get("name") == name
    )


def _render(value, variables):
    templar = Templar(loader=DataLoader(), variables=variables)
    return templar.template(trust_as_template(value))


def test_token_leaf_defaults_name_the_homeassistant_grammar_parts():
    assert DEFAULTS["homeassistant_api_token_leaf"] == {
        "service": "homeassistant",
        "instance": "main",
        "access": "rw",
    }
    assert "zone" not in DEFAULTS["homeassistant_api_token_leaf"]
    assert DEFAULTS["homeassistant_arrangement_mount"] == "config"
    assert DEFAULTS["homeassistant_arrangement_path"] == "openbao/arrangement"


def test_published_arrangement_read_uses_the_controller_side_pattern():
    include_path = API_TOKEN_INCLUDE["ansible.builtin.include_tasks"]
    assert include_path == (
        "{{ role_path }}/../../playbooks/tasks/read_openbao_leaves.yml"
    )
    resolved_include_path = Path(include_path.replace("{{ role_path }}", str(ROLE)))
    assert resolved_include_path.resolve() == (
        ROOT / "playbooks/tasks/read_openbao_leaves.yml"
    ).resolve()
    assert resolved_include_path.is_file()
    read = _task("Read the published secrets arrangement")
    request = read["community.hashi_vault.vault_kv2_get"]
    assert request == {
        "url": "{{ lookup('env', 'BAO_ADDR') | regex_replace('/+$', '') }}",
        "auth_method": "token",
        "token": "{{ lookup('env', 'BAO_TOKEN') }}",
        "engine_mount_point": "{{ openbao_arrangement_mount }}",
        "path": "{{ openbao_arrangement_path }}",
        "ca_cert": "{{ openbao_ca_path }}",
        "proxies": {"http": "", "https": ""},
    }
    assert read["register"] == "openbao_arrangement_read"
    assert read["failed_when"] is False
    assert read["delegate_to"] == "localhost"
    assert read["connection"] == "local"
    assert read["become"] is False
    assert read["vars"]["ansible_become"] is False
    assert read["check_mode"] is False
    assert read["changed_when"] is False
    assert read["no_log"] is True
    assert (
        API_TOKEN_INPUTS["openbao_arrangement_mount"]
        == "{{ homeassistant_arrangement_mount }}"
    )
    assert (
        API_TOKEN_INPUTS["openbao_arrangement_path"]
        == "{{ homeassistant_arrangement_path }}"
    )
    assert (
        API_TOKEN_INPUTS["openbao_arrangement_result_fact"]
        == "homeassistant_arrangement_read"
    )

    publish = _task("Publish the requested arrangement result fact")
    assert publish["ansible.builtin.set_fact"] == {
        "{{ openbao_arrangement_result_fact }}": "{{ openbao_arrangement_read }}"
    }
    assert publish["no_log"] is True


def test_arrangement_guard_requires_a_successful_read_with_a_services_list():
    guard_task = _task("Require the published secrets arrangement services list")
    guard = guard_task["ansible.builtin.assert"]
    assert API_TOKEN_INPUTS["openbao_arrangement_failure_message"] == (
        "Reading the published secrets arrangement failed, so the Home Assistant "
        "API token leaf cannot be resolved."
    )
    assert guard["fail_msg"] == "{{ openbao_arrangement_failure_message }}"
    assert guard["quiet"] is True
    assert guard_task["no_log"] is True
    for result, expected in (
        ({"secret": {"document": '{"services": [{"zone": "int"}]}' }}, [True, True]),
        (
            {"msg": "Forbidden", "secret": {"document": '{"services": []}'}},
            [False, True],
        ),
        ({"secret": {"document": '{"other": []}'}}, [True, False]),
        ({"secret": {"document": '{"services": {}}'}}, [True, False]),
    ):
        templar = Templar(
            loader=DataLoader(),
            variables={
                "openbao_arrangement_result_fact": "homeassistant_arrangement_read",
                "homeassistant_arrangement_read": result,
            },
        )
        actual = [
            templar.evaluate_conditional(trust_as_template(condition))
            for condition in guard["that"]
        ]
        assert actual == expected, result


def test_path_facts_use_the_shared_resolver_and_field_kind():
    path_task = _task("Resolve requested OpenBao leaf paths")
    facts = path_task["ansible.builtin.set_fact"]
    assert set(facts) == {
        "{{ item.mount_fact }}",
        "{{ item.path_fact }}",
        "{{ item.field_fact }}",
    }
    assert path_task["no_log"] is True
    assert "form='mount'" in facts["{{ item.mount_fact }}"]
    assert "services=openbao_arrangement_services" in facts["{{ item.mount_fact }}"]
    assert "form='path'" in facts["{{ item.path_fact }}"]
    assert "services=openbao_arrangement_services" in facts["{{ item.path_fact }}"]
    assert "form='field'" in facts["{{ item.field_fact }}"]
    assert "dryvist.homelab.secret_path" in facts["{{ item.field_fact }}"]
    assert "from_json).services" in path_task["vars"]["openbao_arrangement_services"]
    leaf = API_TOKEN_INPUTS["openbao_secret_leaves"][0]
    assert leaf == {
        "result_fact": "homeassistant_api_token_secret",
        "mount_fact": "homeassistant_api_token_mount",
        "path_fact": "homeassistant_api_token_path",
        "field_fact": "homeassistant_api_token_field",
        "resolver_input": "{{ homeassistant_api_token_leaf }}",
        "field_input": "{{ homeassistant_api_token_leaf | combine({'kind': 'API_TOKEN'}) }}",
    }


def test_token_read_uses_resolved_mount_and_path():
    read = _task("Read requested OpenBao secret leaves")
    request = read["community.hashi_vault.vault_kv2_get"]
    assert request == {
        "url": "{{ lookup('env', 'BAO_ADDR') | regex_replace('/+$', '') }}",
        "auth_method": "token",
        "token": "{{ lookup('env', 'BAO_TOKEN') }}",
        "engine_mount_point": "{{ lookup('vars', item.mount_fact) }}",
        "path": "{{ lookup('vars', item.path_fact) }}",
        "ca_cert": "{{ openbao_ca_path }}",
        "proxies": {"http": "", "https": ""},
    }
    assert read["failed_when"] is False
    assert read["delegate_to"] == "localhost"
    assert read["connection"] == "local"
    assert read["become"] is False
    assert read["vars"]["ansible_become"] is False
    assert read["check_mode"] is False
    assert read["changed_when"] is False
    assert read["no_log"] is True
    assert read["loop"] == "{{ openbao_secret_leaves }}"
    assert read["register"] == "openbao_secret_leaf_reads"

    publish = _task("Publish requested OpenBao secret result facts")
    assert set(publish["ansible.builtin.set_fact"]) == {"{{ item.item.result_fact }}"}
    result_expression = " ".join(
        publish["ansible.builtin.set_fact"]["{{ item.item.result_fact }}"].split()
    )
    assert result_expression == (
        "{{ item | dict2items | rejectattr('key', 'in', ['item', "
        "'ansible_loop_var']) | items2dict }}"
    )
    assert publish["loop"] == "{{ openbao_secret_leaf_reads.results }}"
    assert publish["no_log"] is True


def test_token_never_appears_in_a_logged_fact_name():
    # The resolved fact carries the token; the task that sets it must be
    # no_log and the fact name static (never templated from secret material).
    resolve = _task("Resolve the Home Assistant API token")
    assert set(resolve["ansible.builtin.set_fact"]) == {"homeassistant_api_token"}


def test_every_task_that_handles_token_material_is_no_log():
    tasks = (
        _task("Read requested OpenBao secret leaves"),
        _task("Publish requested OpenBao secret result facts"),
        _task("Reject Home Assistant API token read errors other than an absent path"),
        _task("Resolve the Home Assistant API token"),
    )
    assert all(task["no_log"] is True for task in tasks)


def test_only_an_absent_path_is_accepted_as_a_read_error():
    guard_task = _task(
        "Reject Home Assistant API token read errors other than an absent path"
    )
    guard = guard_task["ansible.builtin.assert"]
    assert guard["that"] == [
        "homeassistant_api_token_secret.msg is not defined or "
        "homeassistant_api_token_secret.msg is search('^Invalid or missing path')"
    ]
    assert guard_task["no_log"] is True
    for result, accepted in (
        ({"msg": "Invalid or missing path ['homeassistant/main/rw']"}, True),
        (
            {"msg": "Invalid or missing path ['homeassistant/main/rw'] with secret "
             "version 'latest'. Check the path or secret version."},
            True,
        ),
        ({}, True),
        ({"secret": {"HOMEASSISTANT_MAIN_RW_API_TOKEN": SAMPLE_TOKEN}}, True),
        ({"msg": "Forbidden: Permission Denied to path ['homeassistant/main/rw']."}, False),
        ({"msg": "connection refused"}, False),
        ({"msg": "Internal Server Error"}, False),
    ):
        templar = Templar(loader=DataLoader(), variables={"homeassistant_api_token_secret": result})
        assert templar.evaluate_conditional(trust_as_template(guard["that"][0])) is accepted, result


def test_token_is_resolved_from_its_grammar_field_and_absent_yields_empty():
    resolve = _task("Resolve the Home Assistant API token")["ansible.builtin.set_fact"]
    field = "HOMEASSISTANT_MAIN_RW_API_TOKEN"
    for response, expected in (
        ({"msg": "Invalid or missing path ['homeassistant/main/rw']"}, ""),
        ({"secret": None}, ""),
        ({"secret": {}}, ""),
        ({"secret": {"other_field": "x"}}, ""),
        ({"secret": {field: SAMPLE_TOKEN}}, SAMPLE_TOKEN),
    ):
        templar = Templar(
            loader=DataLoader(),
            variables={
                "homeassistant_api_token_secret": response,
                "homeassistant_api_token_field": field,
            },
        )
        resolved = {
            name: templar.template(trust_as_template(expression))
            for name, expression in resolve.items()
        }
        assert resolved == {"homeassistant_api_token": expected}, response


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


def test_companion_flags_all_default_false():
    assert {
        key: value for key, value in DEFAULTS.items()
        if key.startswith("homeassistant_companion_")
    } == {
        f"homeassistant_companion_{name}_enabled": False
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
        assert include["vars"] == {
            base_var: "{{ homeassistant_data_dir }}/" + name
        }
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
