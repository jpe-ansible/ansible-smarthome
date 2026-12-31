from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_guest_baseline_follows_loader_and_uses_monitoring_only():
    plays = yaml.safe_load((REPO_ROOT / "playbooks/site.yml").read_text(encoding="utf-8"))

    assert [play["ansible.builtin.import_playbook"] for play in plays[:2]] == [
        "../inventory/load_tofu.yml",
        "jacobpevans.platform.baseline",
    ]
    assert plays[1]["vars"] == {
        "baseline_hosts": "homeassistant_group",
        "baseline_monitoring_only": True,
    }
