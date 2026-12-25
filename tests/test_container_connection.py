from pathlib import Path

import jinja2
import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_container_that_declares_ssh_is_reached_through_its_node():
    tasks = yaml.safe_load((REPO_ROOT / "inventory/load_tofu.yml").read_text(encoding="utf-8"))[0]["tasks"]
    containers = next(
        task["ansible.builtin.add_host"]
        for task in tasks
        if "tofu_data.containers" in str(task.get("loop"))
    )

    connection = jinja2.Template(containers["ansible_connection"]).render(
        item={"value": {"ansible_connection": "ssh"}}
    )

    # ansible_host is the node: ssh would end there and not in the container.
    assert "tofu_data.nodes" in containers["ansible_host"]
    assert connection == "community.proxmox.proxmox_pct_remote"
