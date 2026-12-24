"""The configuration is deployed only after Home Assistant has accepted it."""

from pathlib import Path

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

REPO = Path(__file__).resolve().parents[1]
ROLE = REPO / "roles/homeassistant"
SHARED = yaml.safe_load((REPO / "inventory/group_vars/all.yml").read_text(encoding="utf-8"))
DEFAULTS = yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))
MAIN_TASKS = yaml.safe_load((ROLE / "tasks/main.yml").read_text(encoding="utf-8"))
CONFIG_TASKS = yaml.safe_load((ROLE / "tasks/config.yml").read_text(encoding="utf-8"))


def _holds(condition, leaf):
    names = ("homeassistant_config_leaf", "homeassistant_config_repo")
    variables = {name: trust_as_template(value) for name, value in SHARED.items()}
    variables |= {name: trust_as_template(DEFAULTS[name]) for name in names}
    variables["homeassistant_config_secrets"] = {
        key: trust_as_template(value)
        for key, value in DEFAULTS["homeassistant_config_secrets"].items()
    }
    variables["homeassistant_api_token_secret"] = {"secret": leaf}
    templar = Templar(loader=DataLoader(), variables=variables)
    return templar.evaluate_conditional(trust_as_template(condition))


def test_nothing_is_deployed_until_the_leaf_names_a_repository():
    deploy = next(
        task
        for task in MAIN_TASKS
        if task.get("ansible.builtin.include_tasks") == "config.yml"
    )
    assert not _holds(deploy["when"], {"HOMEASSISTANT_MAIN_RW_API_TOKEN": "x"})
    assert _holds(
        deploy["when"],
        {"HOMEASSISTANT_MAIN_RW_CONFIG_REPO": "https://example.test/config.git"},
    )


def test_a_missing_phone_stops_the_run():
    (condition,) = CONFIG_TASKS[0]["ansible.builtin.assert"]["that"]
    one_phone = {"HOMEASSISTANT_MAIN_RW_PHONE_PRIMARY": "mobile_app_a"}
    both_phones = {**one_phone, "HOMEASSISTANT_MAIN_RW_PHONE_SECONDARY": "mobile_app_b"}
    assert not _holds(condition, one_phone)
    assert _holds(condition, both_phones)


def test_a_failed_check_stops_the_run_before_any_running_file_is_replaced():
    tasks = [task["name"] for task in CONFIG_TASKS]
    check = tasks.index("Let Home Assistant check the staged configuration")
    assert CONFIG_TASKS[check]["community.docker.docker_container"]["detach"] is False
    assert not {"failed_when", "ignore_errors"} & CONFIG_TASKS[check].keys()
    replaced = [
        index
        for index, task in enumerate(CONFIG_TASKS)
        if (task.get("ansible.builtin.copy") or {})
        .get("dest", "")
        .startswith("{{ homeassistant_data_dir }}/config/")
    ]
    assert len(replaced) == 2
    assert min(replaced) > check
