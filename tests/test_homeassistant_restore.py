"""Home Assistant backup restore task contracts."""

import json
from pathlib import Path

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles/homeassistant"
DEFAULTS = yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))
MAIN_TASKS = yaml.safe_load((ROLE / "tasks/main.yml").read_text(encoding="utf-8"))
RESTORE_TASKS = yaml.safe_load((ROLE / "tasks/restore.yml").read_text(encoding="utf-8"))


def _named_task(tasks, name):
    return next(task for task in tasks if task.get("name") == name)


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


def test_restore_resolves_the_named_management_token_and_renders_native_instruction():
    resolver = _named_task(
        _named_task(
            RESTORE_TASKS,
            "Restore the Home Assistant backup when it has not been restored",
        )["block"],
        "Resolve the source Home Assistant token through OpenBao",
    )
    token_field = _named_task(
        _named_task(
            RESTORE_TASKS,
            "Restore the Home Assistant backup when it has not been restored",
        )["block"],
        "Derive the source Home Assistant token field name",
    )
    assert resolver["ansible.builtin.include_role"]["name"] == (
        "dryvist.homelab.openbao_secrets"
    )
    assert resolver["vars"]["openbao_secrets_domains"][0]["paths"] == [
        {"service": "homeassistant", "instance": "main", "scope": "management"}
    ]
    assert resolver["no_log"] is True
    assert "'kind': 'API_TOKEN'" in token_field["ansible.builtin.set_fact"][
        "homeassistant_restore_token_field"
    ]

    instruction = _named_task(
        _named_task(
            RESTORE_TASKS,
            "Restore the Home Assistant backup when it has not been restored",
        )["block"],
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
