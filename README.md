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

## Bambuddy

`playbooks/site.yml` deploys Bambuddy, a local Bambu Lab printer manager, with
its own `bambuddy` tag. Run
`ansible-playbook -i inventory/hosts.yml playbooks/site.yml --tags bambuddy`
to deploy it. The play
adds the printer and login from OpenBao through the
`jacobpevans.home_assistant.bambuddy` collection role.

## Speech

The Home Assistant role deploys the Wyoming speech-to-text and text-to-speech
services beside Home Assistant, on the guest's CPU. Set
`homeassistant_wyoming_whisper_model` to choose the speech-to-text model, or set
`homeassistant_companion_wyoming_enabled` to `false` to leave both services out.

The first start downloads the models. With `auto` and English, the speech-to-text
service needs about 1 GB of memory.

## Home Assistant backup restore

The Home Assistant role can restore one backup from another instance through
Home Assistant Core's native startup restore mechanism. Restore is disabled by
default. Set `homeassistant_restore_enabled` to `true`, provide
`homeassistant_restore_source_url` and `homeassistant_restore_backup_id`, and
keep the API token in OpenBao. The role reuses the token resolved by
`roles/homeassistant/tasks/api_token.yml`; it does not accept a separate
restore-token variable.

The restore counts as successful when the source instance's token works on the
restored instance. A successful restore creates
`<homeassistant_data_dir>/.restore-<backup-id>.done`. Later converges skip that
backup ID. Choose a different ID to restore a different backup. The current
Home Assistant collection tag sets `home_assistant_version` to `2026.12.2`,
which meets the minimum version required by the backup contract; keep the image
at or above the version recorded in a backup.

The role leaves the reverse-proxy settings alone while a restore is pending or
Home Assistant has no user yet, because it accepts no API token until then.

## Govee automations

Set `homeassistant_govee_automations_enabled` to `true` to have the role manage
Govee light automations through Home Assistant's automation configuration API.
`homeassistant_govee_leader_entity` selects the light whose color, brightness,
and effect are followed by the other Govee lights; leave it empty to disable
that automation. `homeassistant_govee_holidays` defines the `{name, start,
end, effect}` date windows used at sunset, and `homeassistant_govee_off_time`
sets when all Govee lights turn off. The defaults cover Christmas from
December 1 through December 26 and turn the lights off at 23:30.
`homeassistant_govee_brightness_max_pct` sets daytime brightness and
`homeassistant_govee_brightness_min_pct` sets the overnight floor (10% by
default). Brightness follows the sun and is reapplied after scene rotation to
every Govee light that is already on; lights that are off stay off.
`homeassistant_govee_excluded_scenes` lists near-solid-red scenes the rotation refuses.

## Govee automations on another Home Assistant

Run `playbooks/govee-automations.yml` with `homeassistant_govee_api_url`
supplied at run time:

```sh
nix develop --command env ANSIBLE_COLLECTIONS_PATH=.ansible/collections \
  ansible-playbook -i inventory/hosts.yml -c local playbooks/govee-automations.yml \
  -e "homeassistant_govee_api_url=${HOMEASSISTANT_GOVEE_API_URL}"
```

Set `homeassistant_govee_allow_http: true` only for a Home Assistant instance reachable only over plain HTTP on a trusted LAN.

## Assistant skills

`skills/` holds what the smart-home assistant knows how to do, one directory per
skill with a `SKILL.md`. The agent bundle copies the tree as it is, so a change
here reaches the assistant with the next bundle and deploy.

| Skill | Use |
| --- | --- |
| `christmas-lights` | Choose, pause and check the light show |
| `home-status` | Answer state questions, write the daily digest |
| `printing-3d` | Prepare and queue a print that a person starts |
| `device-care` | Find broken devices, file tasks, weekly review |

## Runtime environment variable names

- `BAO_ADDR`
- `BAO_CACERT`
- `BAO_TOKEN`
- `PROXMOX_DOMAIN`
- `PROXMOX_SSH_KEY_PATH`
- `PROXMOX_SUBDOMAIN`
- `TOFU_INVENTORY_PATH`
- `TOFU_INVENTORY_S3_URI`

## Nautobot job

`jobs/` holds the Nautobot job that copies active Home Assistant devices into Nautobot. Nautobot loads it
through a Git repository record that provides jobs; the empty `__init__.py` files make the repository and `jobs/`
importable. Modules in `jobs/` import each other relatively, because Nautobot prefixes them with the record's slug.

## Validate

The tests check that the restore instruction carries exactly the keys Home Assistant Core reads
(`path`, `password`, `remove_after_restore`, `restore_database`, `restore_homeassistant`) from
`homeassistant/backup_restore.py`'s `RestoreBackupFileContent`, and that every restore action is
gated by the marker. The end-to-end restore runs only in the cutover converge, not in CI.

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
