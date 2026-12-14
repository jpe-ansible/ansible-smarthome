# AI Agents Configuration

## Repository scope

This repository owns the Home Assistant Ansible consumer: its role, dynamic
inventory mapping, and site playbook. Keep the converge behavior aligned with
the Home Assistant play and role it imports.

## Inventory and environment

- Resolve managed hosts from the published inventory; do not add static hosts.
- Map only the `homeassistant` tag to `homeassistant_group`.
- Keep host facts and environment-specific values in their existing runtime sources.
- Never commit secret values, hostnames, addresses, domains, or private topology.

## Ansible changes

- Keep collection and shared-role dependencies pinned in `requirements.yml`.
- Reference shared roles by fully qualified collection name.
- Preserve role behavior unless a task explicitly authorizes a behavior change.
- Do not add custom scripts or weaken lint, hooks, or tests.

## Validation

Run repository commands from the Nix development shell. Before completion, run the checks documented in `README.md` and report each result separately.
