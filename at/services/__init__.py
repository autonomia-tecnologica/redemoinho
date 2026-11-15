"""The programs the BINARY carries: `gitleaks` () and the spelling-checker.

This package used to hold the whole environment of §7 — Podman, the VPN, the
DNS, the identity provider, the notifier, the orchestration and the switch — and
then the Caddy and the Authelia that fronted the WebApp (). The first half
left `at-cli` and became `at-deploy` (). The second left with : the
TLS and the identity in front of AT are the instance's infra now (ARCH §7b), not
a thing `at-cli` unpacks.

What is left are two third parties that are not the environment's, and both are
there for the same reason: §3 pins a package by carrying it, and the artifact
that carries it is where the pin lives.

The first is `gitleaks`, the scanner `at-cli secret scan` walks the folder with
(). It travels in `at-cli` only: the deploy has no scanning word, and
embedding it there would pay the megabytes for a door nobody knocks on. The walk
and the answer are `at/core/scanner.py`'s; what lives here is the payload and the
unpacking, through `_common.py`.

The second is the spelling-checker (LanguageTool), the service the WebApp starts
on loopback for the prose checks. It travels in `at-cli` only, for the same reason.
"""
