# Ansible Smarthome

This repository converges the Home Assistant guest from the published
infrastructure inventory. The `homeassistant` role supplies the deployment
configuration, while pinned collections provide shared Docker setup and Home
Assistant deployment tasks.

## Installation

Install the pinned collections in the Nix development shell. All of them come from
git, so the installation does not depend on Ansible Galaxy:

```sh
nix develop --command ansible-galaxy collection install -r requirements.yml -p .ansible/collections
```

## Usage

Run the site playbook:

```sh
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

People sign in through Authelia, and a first sign-in creates their account in
the `Household` group. Bambuddy skips its Authelia sign-in when that group does
not exist, so create it before the first deploy: the `Operators` rights, plus
reading all files, archives and queue items, without changing printers. The local
administrator signs in at `/login?fallback=local`.

## Ring cameras

`roles/ring` runs [ring-mqtt](https://github.com/tsightler/ring-mqtt) and an MQTT
broker of its own beside Home Assistant. It is off by default, has its own `ring`
tag, and shares nothing with the Home Assistant role. To set it up:

1. Store a password of at least 20 letters and digits in OpenBao, in the leaf that
   `ring_password_leaf` names, as `RING_MQTT_MAIN_RW_PASSWORD`.
2. Set `ring_enabled` to `true` in the Ring play and run the playbook with `--tags ring`.
3. Sign in to Ring once on port 55123 of the guest. ring-mqtt then keeps its own token.
4. In Home Assistant, add the MQTT integration: broker `127.0.0.1`, port 1883, user `ring`.

Each camera streams on port 8554, with the same user and password.

To take Ring out, remove its containers and `/opt/ring` on the guest, then delete
the role and its play.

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

## Home Assistant configuration

The role deploys the `config/` folder of a separate Git repository. Home Assistant
first checks the new files in a throwaway container. Only a passed check lets the
role replace the running files, and a change restarts Home Assistant. Ansible keeps
a copy of each configuration file it replaces, but not of `secrets.yaml`. An edit made
in the user interface lasts until the next run, so make lasting changes in the
repository. A file deleted there stays on the guest and needs deleting there too.

Three fields of the API token's leaf control this:

- `HOMEASSISTANT_MAIN_RW_CONFIG_REPO`: the HTTPS address of the repository. Without
  it, the role deploys no configuration.
- `HOMEASSISTANT_MAIN_RW_PHONE_PRIMARY` and `HOMEASSISTANT_MAIN_RW_PHONE_SECONDARY`:
  the notify action of each phone, without `notify.`.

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
