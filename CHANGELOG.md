# Changelog

## [0.10.1](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.10.0...v0.10.1) (2027-01-02)


### Performance Improvements

* **inventory:** add the container with the shared role ([#48](https://github.com/jpe-ansible/ansible-smarthome/issues/48)) ([303732d](https://github.com/jpe-ansible/ansible-smarthome/commit/303732d3dc9a226c114bcda4494e0b6d8da3e79b))

## [0.10.0](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.9.0...v0.10.0) (2026-12-31)


### Features

* **baseline:** give the Home Assistant guest time, metrics and log forwarding ([#41](https://github.com/jpe-ansible/ansible-smarthome/issues/41)) ([ec4386b](https://github.com/jpe-ansible/ansible-smarthome/commit/ec4386b1da8407776f9049650cf88e4c76ee406e))

## [0.9.0](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.8.3...v0.9.0) (2026-12-31)


### Features

* **bambuddy:** keep sensor history for 36500 days ([#42](https://github.com/jpe-ansible/ansible-smarthome/issues/42)) ([d174d0d](https://github.com/jpe-ansible/ansible-smarthome/commit/d174d0dcb165249ca4c4ea62c3212be687a70d17))

## [0.8.3](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.8.2...v0.8.3) (2026-12-31)


### Bug Fixes

* **ansible:** read host facts in every run ([#43](https://github.com/jpe-ansible/ansible-smarthome/issues/43)) ([d2c31f7](https://github.com/jpe-ansible/ansible-smarthome/commit/d2c31f7a64894a05ac15b81711349574b642baed))

## [0.8.2](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.8.1...v0.8.2) (2026-12-29)


### Bug Fixes

* **requirements:** release the collections installed from git ([#39](https://github.com/jpe-ansible/ansible-smarthome/issues/39)) ([26b8a43](https://github.com/jpe-ansible/ansible-smarthome/commit/26b8a4395895fc89c22abad6084a7a39e618d80b))

## [0.8.1](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.8.0...v0.8.1) (2026-12-25)


### Bug Fixes

* **inventory:** always reach a container through its node ([#32](https://github.com/jpe-ansible/ansible-smarthome/issues/32)) ([39b6520](https://github.com/jpe-ansible/ansible-smarthome/commit/39b6520133de72589e697604129ab4fb78aebca9))

## [0.8.0](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.7.0...v0.8.0) (2026-12-25)


### Features

* **ring:** add Ring cameras as a role and play of their own ([#33](https://github.com/jpe-ansible/ansible-smarthome/issues/33)) ([b8e0e30](https://github.com/jpe-ansible/ansible-smarthome/commit/b8e0e30f2629b8a67d97758ec827d75e84e47886))

## [0.7.0](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.6.0...v0.7.0) (2026-12-24)


### Features

* **homeassistant:** deploy the configuration from its repository ([#30](https://github.com/jpe-ansible/ansible-smarthome/issues/30)) ([995b716](https://github.com/jpe-ansible/ansible-smarthome/commit/995b716f88673865e80ea883b385459e21647814))

## [0.6.0](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.5.1...v0.6.0) (2026-12-23)


### Features

* **skills:** cover the tree lights and the chandelier in the light show ([140dd04](https://github.com/jpe-ansible/ansible-smarthome/commit/140dd04bc94b6ee6393eabbaaa115dd10f6e6863))
* **skills:** leave the plate check to a person ([6363036](https://github.com/jpe-ansible/ansible-smarthome/commit/6363036ad242d5aee2a1afc4697a32f335a0d36d))


### Bug Fixes

* **repo:** remove the assistant skills, they are not Ansible content ([8d617f8](https://github.com/jpe-ansible/ansible-smarthome/commit/8d617f8005fc7a0f371aa7355031da0171f4214c))
* **repo:** remove the assistant skills, they are not Ansible content ([#28](https://github.com/jpe-ansible/ansible-smarthome/issues/28)) ([9432fdd](https://github.com/jpe-ansible/ansible-smarthome/commit/9432fdd2c272a7d5affea980be17eb824cb306fb))

## [0.5.1](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.5.0...v0.5.1) (2026-12-23)


### Bug Fixes

* **bambuddy:** return from the sign-in to the public address ([#26](https://github.com/jpe-ansible/ansible-smarthome/issues/26)) ([ab94f28](https://github.com/jpe-ansible/ansible-smarthome/commit/ab94f28ecb6907e2b4c7bbe3b084c5e6a2788e31))

## [0.5.0](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.4.0...v0.5.0) (2026-12-23)


### Features

* **bambuddy:** sign people in through Authelia ([#19](https://github.com/jpe-ansible/ansible-smarthome/issues/19)) ([c7f1ea1](https://github.com/jpe-ansible/ansible-smarthome/commit/c7f1ea1d05b9593f9d178aa601b0f78689dfe23a))

## [0.4.0](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.3.0...v0.4.0) (2026-12-23)


### Features

* **homeassistant:** drop the Govee automation generator ([#22](https://github.com/jpe-ansible/ansible-smarthome/issues/22)) ([bc0aca7](https://github.com/jpe-ansible/ansible-smarthome/commit/bc0aca780e9c24d9cceeccfc78a34a75190b7aa4))
* **nautobot:** add the smart-home device job ([#24](https://github.com/jpe-ansible/ansible-smarthome/issues/24)) ([927b026](https://github.com/jpe-ansible/ansible-smarthome/commit/927b0267d2ea74786549b38c5d6ab423b0aff660))
* **skills:** report the room with stale air once a day ([#20](https://github.com/jpe-ansible/ansible-smarthome/issues/20)) ([a4228db](https://github.com/jpe-ansible/ansible-smarthome/commit/a4228dbe93c2b7e552d3bcff1a748fb324f2a5bb))

## [0.3.0](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.2.0...v0.3.0) (2026-12-22)


### Features

* **homeassistant:** run speech recognition on the guest CPU ([#15](https://github.com/jpe-ansible/ansible-smarthome/issues/15)) ([6db568d](https://github.com/jpe-ansible/ansible-smarthome/commit/6db568d1429790c6c30a1d9e4c924c21032d5d64))


### Bug Fixes

* **homeassistant:** check a restore with the source token ([#17](https://github.com/jpe-ansible/ansible-smarthome/issues/17)) ([5114d6c](https://github.com/jpe-ansible/ansible-smarthome/commit/5114d6cb962b67ab03bf1bade5e0d97951b2e81d))
* **homeassistant:** leave the proxy settings alone until a restore has run ([#18](https://github.com/jpe-ansible/ansible-smarthome/issues/18)) ([927ef20](https://github.com/jpe-ansible/ansible-smarthome/commit/927ef20e6942c993b0c4e040629af1dde49d537b))

## [0.2.0](https://github.com/jpe-ansible/ansible-smarthome/compare/v0.1.0...v0.2.0) (2026-12-20)


### Features

* **bambuddy:** deploy Bambuddy with its login on and the printer added ([#10](https://github.com/jpe-ansible/ansible-smarthome/issues/10)) ([2f90a6c](https://github.com/jpe-ansible/ansible-smarthome/commit/2f90a6c09e0111198d0c4ca97f8eb4fdaa42ab38))
* **ci:** enable tagged smarthome playbook releases ([#13](https://github.com/jpe-ansible/ansible-smarthome/issues/13)) ([06a4d62](https://github.com/jpe-ansible/ansible-smarthome/commit/06a4d62a172ab3085ade20df8590cef9ef3e549f))
* **govee:** rotate Govee lights through matched scene sets ([#11](https://github.com/jpe-ansible/ansible-smarthome/issues/11)) ([59219ee](https://github.com/jpe-ansible/ansible-smarthome/commit/59219ee4e55a038fe58685bc369b121f847bc476))
* **homeassistant:** converge Home Assistant from this repository ([#1](https://github.com/jpe-ansible/ansible-smarthome/issues/1)) ([6bf1b6a](https://github.com/jpe-ansible/ansible-smarthome/commit/6bf1b6a9948ad7c914d839b686457e4dc30df346))
* **homeassistant:** dim Govee lights after sunset and refuse red-only scenes ([#12](https://github.com/jpe-ansible/ansible-smarthome/issues/12)) ([b1ace56](https://github.com/jpe-ansible/ansible-smarthome/commit/b1ace56b27ebacb397550229d66a511f1ae9d485))
* **homeassistant:** push Govee lighting automations through the automation config API ([#9](https://github.com/jpe-ansible/ansible-smarthome/issues/9)) ([393c62d](https://github.com/jpe-ansible/ansible-smarthome/commit/393c62d324cd8145f76a75749fd590fcb2be93b3))
* **homeassistant:** read the API token from its grammar leaf through the shared resolver ([#3](https://github.com/jpe-ansible/ansible-smarthome/issues/3)) ([c7b7071](https://github.com/jpe-ansible/ansible-smarthome/commit/c7b7071cebd23bfa1dd06f20fb397faa90efd706))
* **homeassistant:** restore one backup through Home Assistant's own restore ([#2](https://github.com/jpe-ansible/ansible-smarthome/issues/2)) ([08127e4](https://github.com/jpe-ansible/ansible-smarthome/commit/08127e4036ec1495d2f1b50a1d1602d0a62af629))


### Bug Fixes

* **homeassistant:** restore before applying the http settings, and accept an opted-in private http source ([#7](https://github.com/jpe-ansible/ansible-smarthome/issues/7)) ([221fd03](https://github.com/jpe-ansible/ansible-smarthome/commit/221fd0356619609ba73bfc25e3a96fb581a0300b))
* **homeassistant:** write out the post-restore deploy vars instead of merging an anchor ([#8](https://github.com/jpe-ansible/ansible-smarthome/issues/8)) ([f1be21c](https://github.com/jpe-ansible/ansible-smarthome/commit/f1be21c4f17874555b8a53337709a5c4ff434955))
* **inventory:** run localhost tasks under the Python that runs Ansible ([#5](https://github.com/jpe-ansible/ansible-smarthome/issues/5)) ([8fd9f88](https://github.com/jpe-ansible/ansible-smarthome/commit/8fd9f88f75297af9892689aed2c64bde15d918f7))
