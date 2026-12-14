# Ansible Smarthome

This repository converges the Home Assistant guest from the published
infrastructure inventory. The `homeassistant` role supplies the deployment
configuration, while pinned collections provide shared Docker setup and Home
Assistant deployment tasks.

## Run

Enter the Nix development shell, install the pinned collections, then run the site playbook:

```sh
nix develop --command ansible-galaxy collection install -r requirements.yml -p .ansible/collections
nix develop --command env ANSIBLE_COLLECTIONS_PATH=.ansible/collections ansible-playbook -i inventory/hosts.yml playbooks/site.yml
```

The playbook resolves inventory dynamically. It has no static managed hosts.

## Runtime environment variable names

- `BAO_ADDR`
- `BAO_CACERT`
- `BAO_TOKEN`
- `PROXMOX_DOMAIN`
- `PROXMOX_SSH_KEY_PATH`
- `PROXMOX_SUBDOMAIN`
- `TOFU_INVENTORY_PATH`
- `TOFU_INVENTORY_S3_URI`

## Validate

```sh
nix develop --command env ANSIBLE_COLLECTIONS_PATH=.ansible/collections ansible-playbook --syntax-check -i inventory/hosts.yml playbooks/site.yml
nix develop --command ansible-lint
nix develop --command pre-commit run --all-files
nix develop --command python -m pytest -q
nix develop --command env \
  ANSIBLE_COLLECTIONS_PATH=.ansible/collections \
  ANSIBLE_INVENTORY_ENABLED=host_list,yaml \
  ansible-playbook tests/template_render/verify_templates.yml \
  -i localhost, -c local
```
