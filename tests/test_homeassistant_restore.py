"""Home Assistant backup restore task contracts."""

import json
import re
from pathlib import Path

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles/homeassistant"
DEFAULTS = yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))
MAIN_TASKS = yaml.safe_load((ROLE / "tasks/main.yml").read_text(encoding="utf-8"))
RESTORE_TASKS = yaml.safe_load((ROLE / "tasks/restore.yml").read_text(encoding="utf-8"))
RESTORE_TOKEN_VARIABLE = "homeassistant_restore_source_token"
TOKEN_REFERENCE = re.compile(
    r"\b[A-Za-z_][A-Za-z0-9_.]*token[A-Za-z0-9_.]*\b", re.IGNORECASE
)


def _named_task(tasks, name):
    return next(task for task in tasks if task.get("name") == name)


def _all_tasks(tasks):
    for task in tasks:
        yield task
        for section in ("block", "rescue", "always"):
            yield from _all_tasks(task.get(section, []))


def _contains_token_reference(value):
    if isinstance(value, dict):
        return any(
            _contains_token_reference(key) or _contains_token_reference(item)
            for key, item in value.items()
        )
    if isinstance(value, list):
        return any(_contains_token_reference(item) for item in value)
    return isinstance(value, str) and TOKEN_REFERENCE.search(value) is not None


def _task_arguments(task):
    return {
        key: value
        for key, value in task.items()
        if key not in {"name", "block", "rescue", "always"}
    }


def _evaluate(condition, variables):
    templar = Templar(loader=DataLoader(), variables=variables)
    return templar.evaluate_conditional(trust_as_template(condition))


def test_restore_is_disabled_by_default_and_gated_by_the_opt_in():
    restore = _named_task(
        MAIN_TASKS, "Restore one Home Assistant backup through Home Assistant Core"
    )

    assert DEFAULTS["homeassistant_restore_enabled"] is False
    assert restore["ansible.builtin.include_tasks"] == "restore.yml"
    assert restore["when"] == "homeassistant_restore_enabled | bool"
    assert not _evaluate(restore["when"], {"homeassistant_restore_enabled": False})
    assert _evaluate(restore["when"], {"homeassistant_restore_enabled": True})


def test_restore_actions_are_gated_by_the_backup_marker():
    restore = _named_task(
        RESTORE_TASKS, "Restore the Home Assistant backup when it has not been restored"
    )

    assert restore["when"] == "not homeassistant_restore_marker.stat.exists"
    assert not _evaluate(
        restore["when"], {"homeassistant_restore_marker": {"stat": {"exists": True}}}
    )
    assert _evaluate(
        restore["when"], {"homeassistant_restore_marker": {"stat": {"exists": False}}}
    )

    tasks = [task.get("name") for task in restore["block"]]
    assert tasks.index("Read the Home Assistant native restore result") < tasks.index(
        "Require a successful Home Assistant native restore"
    )
    assert tasks.index("Require a successful Home Assistant native restore") < tasks.index(
        "Mark the Home Assistant backup as restored"
    )

    result_read = _named_task(restore["block"], "Read the Home Assistant native restore result")
    result_assert = _named_task(
        restore["block"], "Require a successful Home Assistant native restore"
    )
    assert result_read["ansible.builtin.slurp"]["src"].endswith(
        "/config/.HA_RESTORE_RESULT"
    )
    assert result_assert["ansible.builtin.assert"]["that"] == [
        "homeassistant_restore_result.success is defined",
        "homeassistant_restore_result.success is sameas true",
    ]
    success_condition = result_assert["ansible.builtin.assert"]["that"][1]
    assert _evaluate(success_condition, {"homeassistant_restore_result": {"success": True}})
    assert not _evaluate(
        success_condition, {"homeassistant_restore_result": {"success": False}}
    )


def test_restore_reuses_the_resolved_api_token_and_renders_native_instruction():
    restore_block = _named_task(
        RESTORE_TASKS,
        "Restore the Home Assistant backup when it has not been restored",
    )["block"]
    token = _named_task(
        restore_block,
        "Reuse the Home Assistant API token resolved for the restore source",
    )
    assert token["ansible.builtin.set_fact"] == {
        RESTORE_TOKEN_VARIABLE: "{{ homeassistant_api_token | default('', true) }}"
    }
    assert token["no_log"] is True

    token_tasks = [
        task
        for task in _all_tasks(RESTORE_TASKS)
        if _contains_token_reference(_task_arguments(task))
    ]
    assert token_tasks
    assert all(task.get("no_log") is True for task in token_tasks), [
        task.get("name") for task in token_tasks if task.get("no_log") is not True
    ]

    instruction = _named_task(
        restore_block,
        "Write the Home Assistant native restore instruction",
    )
    templar = Templar(
        loader=DataLoader(),
        variables={"homeassistant_restore_backup_id": "backup-2026.12.2"},
    )
    content = templar.template(
        trust_as_template(instruction["ansible.builtin.copy"]["content"])
    )

    assert json.loads(content) == {
        "path": "/config/backups/backup-2026.12.2.tar",
        "password": None,
        "remove_after_restore": False,
        "restore_database": True,
        "restore_homeassistant": True,
    }


def _template(value, variables):
    templar = Templar(loader=DataLoader(), variables=variables)
    return templar.template(trust_as_template(value))


def test_pending_restore_defers_the_http_settings_until_after_the_restore():
    names = [task.get("name") for task in MAIN_TASKS]
    order = [
        "Check whether a Home Assistant restore is pending",
        "Note whether a Home Assistant restore is pending",
        "Deploy Home Assistant via the jacobpevans.home_assistant collection",
        "Restore one Home Assistant backup through Home Assistant Core",
        "Apply the http settings on the restored Home Assistant",
    ]
    assert [names.index(name) for name in order] == sorted(names.index(name) for name in order)

    pending = _named_task(MAIN_TASKS, "Note whether a Home Assistant restore is pending")[
        "ansible.builtin.set_fact"
    ]["homeassistant_restore_pending"]
    absent = {"stat": {"exists": False}}
    present = {"stat": {"exists": True}}
    skipped = {"skipped": True, "changed": False}
    for enabled, marker, expected in [
        (True, absent, True),
        (True, present, False),
        (False, skipped, False),
    ]:
        variables = {
            "homeassistant_restore_enabled": enabled,
            "homeassistant_restore_marker_before": marker,
        }
        assert str(_template(pending, variables)).strip() == str(expected)

    deploy = _named_task(
        MAIN_TASKS, "Deploy Home Assistant via the jacobpevans.home_assistant collection"
    )
    apply = _named_task(MAIN_TASKS, "Apply the http settings on the restored Home Assistant")
    first_token = deploy["vars"]["home_assistant_api_token"]
    assert _template(first_token, {"homeassistant_restore_pending": True, "homeassistant_api_token": "t"}).strip() == ""
    assert _template(first_token, {"homeassistant_restore_pending": False, "homeassistant_api_token": "t"}).strip() == "t"

    assert apply["ansible.builtin.include_role"] == deploy["ansible.builtin.include_role"]
    assert {k: v for k, v in apply["vars"].items() if k != "home_assistant_api_token"} == {
        k: v for k, v in deploy["vars"].items() if k != "home_assistant_api_token"
    }
    assert _template(apply["vars"]["home_assistant_api_token"], {"homeassistant_api_token": "t"}) == "t"
    assert apply["no_log"] is True
    for is_pending, check_mode, result, expected in [
        (True, False, {"success": True}, True),
        (True, False, {"success": False}, False),
        (True, False, None, False),
        (True, True, {"success": True}, False),
        (False, False, {"success": True}, False),
    ]:
        variables = {"homeassistant_restore_pending": is_pending, "ansible_check_mode": check_mode}
        if result is not None:
            variables["homeassistant_restore_result"] = result
        assert all(_evaluate(condition, variables) for condition in apply["when"]) is expected


def _ip(*octets):
    # Test addresses are built from octets, so the repository holds no private address literal.
    return ".".join(map(str, octets))


def test_restore_source_url_requires_https_or_an_opted_in_rfc1918_http_host():
    restore_block = _named_task(
        RESTORE_TASKS, "Restore the Home Assistant backup when it has not been restored"
    )["block"]
    check = _named_task(restore_block, "Validate the Home Assistant restore source URL")
    condition = check["ansible.builtin.assert"]["that"][1]
    pattern = check["vars"]["homeassistant_restore_rfc1918_pattern"]
    download = _named_task(restore_block, "Download the source Home Assistant backup")
    assert download["ansible.builtin.uri"]["follow_redirects"] == "none"
    assert download["ansible.builtin.uri"]["status_code"] == 200

    assert DEFAULTS["homeassistant_restore_allow_private_http_source"] is False
    for url, opt_in, expected in [
        ("https://ha.example.com", False, True),
        (f"http://{_ip(192, 168, 1, 20)}:8123", False, False),
        (f"http://{_ip(192, 168, 1, 20)}:8123", True, True),
        (f"http://{_ip(10, 1, 2, 3)}", True, True),
        (f"http://{_ip(172, 16, 0, 1)}:8123", True, True),
        (f"http://{_ip(172, 31, 255, 255)}", True, True),
        (f"http://{_ip(172, 32, 0, 1)}", True, False),
        (f"http://{_ip(192, 169, 0, 1)}", True, False),
        (f"http://{_ip(8, 8, 8, 8)}", True, False),
        (f"http://{_ip(192, 168, 1, 300)}", True, False),
        (f"http://{_ip(10, 0, 0, 1)}.example.com", True, False),
        ("http://ha.example.com", True, False),
        (f"http://{_ip(10, 0, 0, 1)}@ha.example.com", True, False),
        (f"http://ha.example.com@{_ip(10, 0, 0, 1)}", True, False),
        (f"http://{_ip(10, 0, 0, 1)}%2F@ha.example.com", True, False),
        (f"http://{_ip(10, 0, 0, 1)}\\@ha.example.com", True, False),
    ]:
        variables = {
            "homeassistant_restore_source_url": url,
            "homeassistant_restore_allow_private_http_source": opt_in,
            "homeassistant_restore_rfc1918_pattern": pattern,
        }
        assert _evaluate(condition, variables) is expected, url


def test_restore_readback_skips_in_check_mode():
    restore_block = _named_task(
        RESTORE_TASKS, "Restore the Home Assistant backup when it has not been restored"
    )["block"]
    for name in [
        "Wait for the restored Home Assistant API to answer",
        "Read the Home Assistant native restore result",
        "Parse the Home Assistant native restore result",
        "Require a successful Home Assistant native restore",
    ]:
        assert _named_task(restore_block, name)["when"] == "not ansible_check_mode", name
